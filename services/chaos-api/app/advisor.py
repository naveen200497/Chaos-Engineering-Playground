"""Rule-based Recovery Advisor that recommends concrete configuration fixes."""

from __future__ import annotations

import yaml

from .models import (
    AdvisorReport,
    AdvisorSuggestion,
    ExperimentMetrics,
    FaultType,
    ResilienceConfig,
)


def _build_k8s_patch_yaml(target_service: str, suggestions: list[AdvisorSuggestion], cfg: ResilienceConfig) -> str:
    target_replicas = max(3, cfg.replicas) if any(s.parameter == "Replicas" for s in suggestions) else cfg.replicas
    target_probe = 5 if any("Health check" in s.parameter for s in suggestions) else (cfg.health_check_interval_s or 5)
    target_cpu = max(500, cfg.cpu_limit_millicores) if any("CPU limit" in s.parameter for s in suggestions) else cfg.cpu_limit_millicores
    target_mem = max(512, cfg.memory_limit_mb) if any("Memory limit" in s.parameter for s in suggestions) else cfg.memory_limit_mb
    target_timeout = min(2000, cfg.timeout_ms) if any("Timeout" in s.parameter for s in suggestions) else cfg.timeout_ms

    patch_doc = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": target_service, "namespace": "chaos-playground"},
        "spec": {
            "replicas": target_replicas,
            "strategy": {
                "type": "RollingUpdate",
                "rollingUpdate": {"maxUnavailable": 0, "maxSurge": 1},
            },
            "template": {
                "spec": {
                    "containers": [
                        {
                            "name": target_service,
                            "env": [
                                {"name": "RESILIENCE_PROFILE", "value": "resilient"},
                                {"name": "RETRY_ENABLED", "value": "true"},
                                {"name": "MAX_RETRIES", "value": "3"},
                                {"name": "TIMEOUT_MS", "value": str(target_timeout)},
                                {"name": "CIRCUIT_BREAKER_ENABLED", "value": "true"},
                            ],
                            "resources": {
                                "requests": {"cpu": "200m", "memory": "256Mi"},
                                "limits": {"cpu": f"{target_cpu}m", "memory": f"{target_mem}Mi"},
                            },
                            "readinessProbe": {
                                "httpGet": {"path": "/readyz", "port": 8001},
                                "periodSeconds": target_probe,
                                "timeoutSeconds": 2,
                                "failureThreshold": 2,
                            },
                            "livenessProbe": {
                                "httpGet": {"path": "/healthz", "port": 8001},
                                "periodSeconds": target_probe,
                                "timeoutSeconds": 2,
                                "failureThreshold": 3,
                            },
                        }
                    ]
                }
            },
        },
    }
    return yaml.safe_dump(patch_doc, sort_keys=False)


def analyze_recovery(
    experiment_id: str,
    fault_type: FaultType,
    target_service: str,
    cfg: ResilienceConfig,
    metrics: ExperimentMetrics,
) -> AdvisorReport:
    suggestions: list[AdvisorSuggestion] = []
    likely_causes: list[str] = []

    observed_mttr = metrics.mttr_s
    savings = 0.0

    # Rule 1: Single replica creates a single point of failure
    if cfg.replicas < 3:
        saving = round(min(observed_mttr * 0.45, 11.5 if cfg.replicas == 1 else 5.0), 1)
        savings += saving
        likely_causes.append(
            f"Only {cfg.replicas} replica running — a single pod crash or restart takes 100% of capacity offline."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="Replicas",
                current=str(cfg.replicas),
                suggested="3",
                reason="Eliminates single point of failure so healthy pods keep serving while a failed pod restarts.",
                impact="high",
                estimated_mttr_saving_s=saving,
            )
        )

    # Rule 2: Missing or slow health checks delay detection and traffic draining
    if not cfg.readiness_probe_enabled or not cfg.liveness_probe_enabled or cfg.health_check_interval_s == 0 or cfg.health_check_interval_s > 10:
        saving = round(min(observed_mttr * 0.35, 9.5), 1)
        savings += saving
        current_hc = "None" if (not cfg.readiness_probe_enabled and not cfg.liveness_probe_enabled) or cfg.health_check_interval_s == 0 else f"Every {cfg.health_check_interval_s}s"
        likely_causes.append(
            "Missing or slow readiness/liveness probes delayed Kubernetes from draining traffic and restarting the pod."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="Health check",
                current=current_hc,
                suggested="Every 5s",
                reason="Fast readiness (/readyz) and liveness (/healthz) probes cut failure detection and restart time drastically.",
                impact="high",
                estimated_mttr_saving_s=saving,
            )
        )

    # Rule 3: Missing HPA limits recovery during CPU/traffic saturation
    if not cfg.hpa_enabled and fault_type in ("cpu_stress", "network_latency", "pod_termination"):
        saving = round(min(observed_mttr * 0.15, 4.0), 1)
        savings += saving
        likely_causes.append(
            "Horizontal Pod Autoscaler (HPA) is disabled, preventing automatic scale-out under sustained load or CPU stress."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="HPA Autoscaling",
                current="Disabled",
                suggested="2–6 pods @ 65% CPU",
                reason="Automatically adds replicas when resource exhaustion pushes latency above SLO targets.",
                impact="medium",
                estimated_mttr_saving_s=saving,
            )
        )

    # Rule 4: Missing retries or circuit breaker worsens DB outage and network latency
    if not cfg.retry_enabled or cfg.max_retries < 2:
        saving = round(min(observed_mttr * 0.18, 4.5 if fault_type in ("db_outage", "network_latency") else 2.0), 1)
        savings += saving
        likely_causes.append(
            "Client retries with exponential backoff are disabled, turning transient errors directly into user-facing 5xx responses."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="Retries",
                current="Disabled" if not cfg.retry_enabled else f"{cfg.max_retries} retries",
                suggested="3 retries (exp. backoff)",
                reason="Absorbs transient network blips and brief pod failovers without failing the caller.",
                impact="high" if fault_type in ("db_outage", "network_latency") else "medium",
                estimated_mttr_saving_s=saving,
            )
        )

    if not cfg.circuit_breaker_enabled and fault_type in ("db_outage", "network_latency"):
        saving = round(min(observed_mttr * 0.15, 3.5), 1)
        savings += saving
        likely_causes.append(
            "No circuit breaker is configured — failing PostgreSQL calls pile up and cascade latency across API workers."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="Circuit breaker",
                current="Disabled",
                suggested="Open after 5 failures (10s reset)",
                reason="Fails fast during database outages and unlocks cached Redis fallback responses.",
                impact="high",
                estimated_mttr_saving_s=saving,
            )
        )

    # Rule 5: Overly generous timeout prolongs hung requests
    if cfg.timeout_ms > 2500:
        saving = round(min(observed_mttr * 0.08, 2.0), 1)
        savings += saving
        suggestions.append(
            AdvisorSuggestion(
                parameter="Request timeout",
                current=f"{cfg.timeout_ms}ms",
                suggested="1500ms",
                reason="Tighter timeouts free blocked worker threads sooner during latency spikes.",
                impact="medium",
                estimated_mttr_saving_s=saving,
            )
        )

    # Rule 6: Tight CPU/memory limits worsen stress experiments
    if cfg.cpu_limit_millicores < 500 and fault_type == "cpu_stress":
        saving = 3.0
        savings += saving
        likely_causes.append(
            f"Tight CPU limit ({cfg.cpu_limit_millicores}m) causes aggressive CFS throttling during compute spikes."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="CPU limit",
                current=f"{cfg.cpu_limit_millicores}m",
                suggested="500m",
                reason="Provides headroom so CPU stress faults do not starve health-check endpoints.",
                impact="medium",
                estimated_mttr_saving_s=saving,
            )
        )

    if cfg.memory_limit_mb < 512 and fault_type == "memory_stress":
        saving = 3.5
        savings += saving
        likely_causes.append(
            f"Low memory limit ({cfg.memory_limit_mb}Mi) increases OOMKill risk during memory pressure."
        )
        suggestions.append(
            AdvisorSuggestion(
                parameter="Memory limit",
                current=f"{cfg.memory_limit_mb}Mi",
                suggested="512Mi",
                reason="Prevents abrupt OOMKills and gives garbage collection breathing room.",
                impact="medium",
                estimated_mttr_saving_s=saving,
            )
        )

    # Compute realistic estimated recovery time floor
    if not suggestions:
        estimated_mttr = observed_mttr
        mttr_reduction_pct = 0.0
        severity = "healthy"
        summary = (
            f"Configuration is well-hardened against {fault_type.replace('_', ' ')}. "
            f"Observed MTTR of {observed_mttr:.1f}s and {metrics.availability_pct:.1f}% availability meet target SLOs."
        )
        if not likely_causes:
            likely_causes.append("No major configuration bottlenecks detected.")
    else:
        floor_mttr = 2.0 if fault_type == "pod_termination" else 2.5
        if observed_mttr <= floor_mttr:
            estimated_mttr = round(max(1.0, observed_mttr * 0.7), 1)
        else:
            estimated_mttr = round(max(floor_mttr, observed_mttr - savings), 1)
            # Ensure a clearly improved estimate when major resilience gaps exist
            if estimated_mttr >= observed_mttr * 0.85 and observed_mttr > 8:
                estimated_mttr = round(max(3.0, observed_mttr * 0.25), 1)
        mttr_reduction_pct = (
            round(((observed_mttr - estimated_mttr) / observed_mttr) * 100.0, 1)
            if observed_mttr > 0
            else 0.0
        )
        severity = "critical" if (observed_mttr >= 12.0 or metrics.availability_pct < 80.0 or len(suggestions) >= 3) else "warning"
        summary = (
            f"Detected {len(suggestions)} resilience gaps contributing to {observed_mttr:.1f}s recovery time "
            f"during {fault_type.replace('_', ' ')}. Applying the suggested configuration is estimated to "
            f"reduce MTTR to ~{estimated_mttr:.1f}s ({mttr_reduction_pct:.0f}% faster)."
        )

    patch_yaml = _build_k8s_patch_yaml(target_service, suggestions, cfg)

    return AdvisorReport(
        experiment_id=experiment_id,
        fault_type=fault_type,
        profile=cfg.profile,
        observed_mttr_s=round(observed_mttr, 1),
        estimated_mttr_s=estimated_mttr,
        mttr_reduction_pct=mttr_reduction_pct,
        severity=severity,
        summary=summary,
        likely_causes=likely_causes,
        suggestions=suggestions,
        kubernetes_patch_yaml=patch_yaml,
    )
