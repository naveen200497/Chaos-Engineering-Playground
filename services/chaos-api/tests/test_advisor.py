from app.advisor import analyze_recovery
from app.models import ExperimentMetrics, ResilienceConfig


def test_advisor_recommends_fixes_for_baseline_pod_kill():
    cfg = ResilienceConfig(
        profile="baseline",
        replicas=1,
        health_check_interval_s=0,
        liveness_probe_enabled=False,
        readiness_probe_enabled=False,
        hpa_enabled=False,
        retry_enabled=False,
        circuit_breaker_enabled=False,
    )
    metrics = ExperimentMetrics(
        total_requests=20,
        failed_requests=14,
        availability_pct=30.0,
        error_rate_pct=70.0,
        mttr_s=28.0,
        p95_latency_ms=450.0,
        avg_latency_ms=320.0,
        resilience_score=22,
        grade="F",
    )

    report = analyze_recovery("exp-test", "pod_termination", "order-api", cfg, metrics)
    assert report.severity == "critical"
    assert report.estimated_mttr_s < 10.0
    params = {s.parameter: s for s in report.suggestions}
    assert params["Replicas"].current == "1"
    assert params["Replicas"].suggested == "3"
    assert params["Health check"].current == "None"
    assert params["Health check"].suggested == "Every 5s"
    assert "readinessProbe" in report.kubernetes_patch_yaml


def test_advisor_healthy_when_resilient():
    cfg = ResilienceConfig(
        profile="resilient",
        replicas=3,
        health_check_interval_s=5,
        liveness_probe_enabled=True,
        readiness_probe_enabled=True,
        hpa_enabled=True,
        hpa_min_replicas=2,
        hpa_max_replicas=6,
        cpu_limit_millicores=500,
        memory_limit_mb=512,
        retry_enabled=True,
        max_retries=3,
        timeout_ms=1500,
        circuit_breaker_enabled=True,
    )
    metrics = ExperimentMetrics(
        total_requests=20,
        failed_requests=1,
        availability_pct=95.0,
        error_rate_pct=5.0,
        mttr_s=2.0,
        p95_latency_ms=110.0,
        avg_latency_ms=55.0,
        resilience_score=96,
        grade="A",
    )

    report = analyze_recovery("exp-ok", "pod_termination", "order-api", cfg, metrics)
    assert report.severity == "healthy"
    assert report.suggestions == []
