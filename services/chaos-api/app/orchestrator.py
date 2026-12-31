"""Experiment orchestrator, real-time telemetry sampler, and profile presets."""

from __future__ import annotations

import logging
import os
import random
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from prometheus_client import Counter, Gauge

from .advisor import analyze_recovery
from .drivers.base import FaultDriver
from .drivers.chaos_mesh import ChaosMeshDriver
from .drivers.http_driver import HttpFaultDriver
from .models import (
    ExperimentCreate,
    ExperimentRecord,
    FaultType,
    MetricSample,
    ResilienceConfig,
)
from .scoring import compute_metrics
from .storage import ExperimentStore

logger = logging.getLogger("chaos-api.orchestrator")

EXPERIMENTS_RUN = Counter(
    "chaos_experiments_total",
    "Total chaos experiments executed",
    ["fault_type", "profile"],
)
LAST_RESILIENCE_SCORE = Gauge(
    "chaos_last_resilience_score",
    "Resilience score (0-100) from the most recent completed experiment",
    ["fault_type", "profile"],
)
LAST_MTTR_SECONDS = Gauge(
    "chaos_last_mttr_seconds",
    "Observed MTTR (seconds) from the most recent completed experiment",
    ["fault_type", "profile"],
)
ACTIVE_EXPERIMENT_FLAG = Gauge(
    "chaos_experiment_active",
    "1 when a chaos experiment is actively running, 0 otherwise",
)

PROFILE_PRESETS: dict[str, ResilienceConfig] = {
    "baseline": ResilienceConfig(
        profile="baseline",
        replicas=1,
        health_check_interval_s=0,
        liveness_probe_enabled=False,
        readiness_probe_enabled=False,
        hpa_enabled=False,
        hpa_min_replicas=1,
        hpa_max_replicas=1,
        cpu_limit_millicores=250,
        memory_limit_mb=256,
        retry_enabled=False,
        max_retries=0,
        timeout_ms=5000,
        circuit_breaker_enabled=False,
    ),
    "resilient": ResilienceConfig(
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
    ),
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChaosOrchestrator:
    def __init__(self) -> None:
        self.target_base_url = os.getenv("ORDER_API_URL", "http://order-api:8001").rstrip("/")
        driver_mode = os.getenv("CHAOS_DRIVER", "http-hooks").lower()
        self.driver: FaultDriver = (
            ChaosMeshDriver(namespace=os.getenv("K8S_NAMESPACE", "chaos-playground"))
            if driver_mode == "chaos-mesh"
            else HttpFaultDriver(self.target_base_url)
        )
        self.store = ExperimentStore()
        self.active_config: ResilienceConfig = (
            self.store.load_active_config() or PROFILE_PRESETS["baseline"].model_copy()
        )

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._active_experiment: ExperimentRecord | None = None
        self._live_samples: deque[MetricSample] = deque(maxlen=120)
        self._rolling_outcomes: deque[bool] = deque(maxlen=25)
        self._target_reachable: bool = False
        self._probe_thread: threading.Thread | None = None
        self._exp_thread: threading.Thread | None = None

    def start(self) -> None:
        self._sync_target_config(self.active_config)
        self._stop_event.clear()
        if self._probe_thread is None or not self._probe_thread.is_alive():
            self._probe_thread = threading.Thread(target=self._telemetry_loop, daemon=True, name="chaos-probe")
            self._probe_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._probe_thread:
            self._probe_thread.join(timeout=1.5)

    def _sync_target_config(self, cfg: ResilienceConfig) -> bool:
        if isinstance(self.driver, HttpFaultDriver):
            return self.driver.push_config(
                {
                    "resilience_profile": cfg.profile,
                    "replicas": cfg.replicas,
                    "health_check_interval_s": cfg.health_check_interval_s,
                    "liveness_probe_enabled": cfg.liveness_probe_enabled,
                    "readiness_probe_enabled": cfg.readiness_probe_enabled,
                    "hpa_enabled": cfg.hpa_enabled,
                    "hpa_min_replicas": cfg.hpa_min_replicas,
                    "hpa_max_replicas": cfg.hpa_max_replicas,
                    "cpu_limit_millicores": cfg.cpu_limit_millicores,
                    "memory_limit_mb": cfg.memory_limit_mb,
                    "retry_enabled": cfg.retry_enabled,
                    "max_retries": cfg.max_retries,
                    "timeout_ms": cfg.timeout_ms,
                    "circuit_breaker_enabled": cfg.circuit_breaker_enabled,
                }
            )
        return True

    def update_config(self, cfg: ResilienceConfig) -> ResilienceConfig:
        with self._lock:
            self.active_config = cfg
        self.store.save_active_config(cfg)
        self._sync_target_config(cfg)
        return cfg

    def apply_preset(self, profile: str) -> ResilienceConfig:
        if profile not in PROFILE_PRESETS:
            raise ValueError(f"Unknown preset: {profile}")
        return self.update_config(PROFILE_PRESETS[profile].model_copy())

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            active = self._active_experiment.model_dump() if self._active_experiment else None
            recent = list(self._live_samples)[-20:]
        latest = recent[-1].model_dump() if recent else None
        return {
            "driver": self.driver.name,
            "target_url": self.target_base_url,
            "target_reachable": self._target_reachable,
            "active_profile": self.active_config.profile,
            "active_config": self.active_config.model_dump(),
            "active_experiment": active,
            "latest_sample": latest,
            "live_samples_count": len(recent),
        }

    def get_live_samples(self, limit: int = 60) -> list[MetricSample]:
        with self._lock:
            return list(self._live_samples)[-limit:]

    def _probe_once(self) -> tuple[int, bool, float, bool]:
        """Returns (status_code, ok, latency_ms, live_hit)."""
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=2.5) as client:
                res = client.get(f"{self.target_base_url}/api/orders")
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                return res.status_code, 200 <= res.status_code < 400, latency_ms, True
        except Exception:
            return 0, False, 0.0, False

    def _simulate_sample(self, fault_type: str | None, elapsed_s: float, cfg: ResilienceConfig) -> tuple[int, bool, float]:
        """Physics-informed telemetry used ONLY if target Order API is unreachable."""
        resilient = cfg.profile == "resilient" or (cfg.replicas >= 3 and cfg.readiness_probe_enabled)
        if not fault_type:
            return 200, True, round(random.uniform(22, 48), 1)

        if fault_type == "pod_termination":
            if resilient:
                if elapsed_s < 3.0:
                    return 503, False, round(random.uniform(180, 420), 1)
                return 200, True, round(random.uniform(35, 95), 1)
            if elapsed_s < 14.0:
                return 503, False, round(random.uniform(300, 900), 1)
            return 200, True, round(random.uniform(55, 140), 1)

        if fault_type == "network_latency":
            if resilient:
                return 200, True, round(random.uniform(140, 290), 1)
            if random.random() < 0.28:
                return 504, False, round(random.uniform(1100, 1650), 1)
            return 200, True, round(random.uniform(420, 760), 1)

        if fault_type == "cpu_stress":
            if resilient:
                return 200, True, round(random.uniform(85, 190), 1)
            if elapsed_s > 3.0 and elapsed_s < 12.0 and random.random() < 0.35:
                return 503, False, round(random.uniform(620, 1200), 1)
            return 200, True, round(random.uniform(280, 560), 1)

        if fault_type == "memory_stress":
            if resilient:
                return 200, True, round(random.uniform(70, 160), 1)
            if elapsed_s > 4.0 and elapsed_s < 13.0 and random.random() < 0.45:
                return 503, False, round(random.uniform(500, 1100), 1)
            return 200, True, round(random.uniform(210, 440), 1)

        # db_outage
        if resilient:
            if elapsed_s < 2.5:
                return 503, False, round(random.uniform(180, 360), 1)
            return 200, True, round(random.uniform(38, 105), 1)  # Redis stale fallback
        return 503, False, round(random.uniform(220, 620), 1)

    def _record_sample(self, status_code: int, ok: bool, latency_ms: float, elapsed_s: float, active_fault: str | None) -> MetricSample:
        self._rolling_outcomes.append(ok)
        avail = round((sum(1 for x in self._rolling_outcomes if x) / len(self._rolling_outcomes)) * 100.0, 2)
        err = round(100.0 - avail, 2)
        sample = MetricSample(
            ts=_iso_now(),
            elapsed_s=round(elapsed_s, 1),
            status_code=status_code,
            ok=ok,
            latency_ms=latency_ms,
            availability_pct=avail,
            error_rate_pct=err,
            active_fault=active_fault,
            profile=self.active_config.profile,
        )
        with self._lock:
            self._live_samples.append(sample)
        return sample

    def _telemetry_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                exp = self._active_experiment
            if exp is None:
                code, ok, lat, live_hit = self._probe_once()
                self._target_reachable = live_hit
                if not live_hit:
                    code, ok, lat = self._simulate_sample(None, 0.0, self.active_config)
                self._record_sample(code, ok, lat, 0.0, None)
            self._stop_event.wait(1.0)

    def start_experiment(self, req: ExperimentCreate) -> ExperimentRecord:
        with self._lock:
            if self._active_experiment is not None:
                raise RuntimeError("Another chaos experiment is already running")
            cfg = self.active_config.model_copy()
            exp_id = f"exp-{uuid.uuid4().hex[:8]}"
            crd_yaml = self.driver.generate_chaos_mesh_yaml(
                exp_id, req.fault_type, req.target_service, req.duration_s, req.params
            )
            record = ExperimentRecord(
                id=exp_id,
                fault_type=req.fault_type,
                target_service=req.target_service,
                profile=cfg.profile,
                status="running",
                driver=self.driver.name,
                duration_s=req.duration_s,
                params=req.params,
                started_at=_iso_now(),
                config_snapshot=cfg,
                chaos_mesh_yaml=crd_yaml,
            )
            self._active_experiment = record
            self.store.save_experiment(record)

        ACTIVE_EXPERIMENT_FLAG.set(1)
        EXPERIMENTS_RUN.labels(fault_type=req.fault_type, profile=cfg.profile).inc()

        self._exp_thread = threading.Thread(
            target=self._run_experiment_lifecycle,
            args=(record.id, req, cfg),
            daemon=True,
            name=f"chaos-exp-{record.id}",
        )
        self._exp_thread.start()
        return record

    def stop_active_experiment(self) -> ExperimentRecord | None:
        with self._lock:
            exp = self._active_experiment
            if exp is None:
                return None
            exp.status = "stopped"
        self.driver.recover(exp.id, exp.fault_type, exp.target_service)
        return exp

    def _effective_downtime(self, fault_type: FaultType, duration_s: int, cfg: ResilienceConfig) -> int:
        if fault_type == "pod_termination":
            if cfg.replicas >= 3 and cfg.readiness_probe_enabled:
                return max(2, min(4, duration_s))
            return duration_s
        return duration_s

    def _run_experiment_lifecycle(self, exp_id: str, req: ExperimentCreate, cfg: ResilienceConfig) -> None:
        samples: list[MetricSample] = []
        t_start = time.monotonic()
        params = dict(req.params)
        if req.fault_type == "pod_termination":
            params["downtime_s"] = self._effective_downtime(req.fault_type, req.duration_s, cfg)

        try:
            self._sync_target_config(cfg)
            inject_meta = self.driver.inject(exp_id, req.fault_type, req.target_service, req.duration_s, params)
            use_live = inject_meta.get("mode") == "live-http" or self.driver.name == "chaos-mesh"

            # Run fault window + 3s recovery observation tail
            total_window = req.duration_s + 3
            while True:
                elapsed = time.monotonic() - t_start
                if elapsed >= total_window:
                    break
                with self._lock:
                    if self._active_experiment and self._active_experiment.status == "stopped":
                        break

                active_label = req.fault_type if elapsed < req.duration_s else None
                if elapsed >= req.duration_s and active_label is None:
                    self.driver.recover(exp_id, req.fault_type, req.target_service)

                if use_live:
                    code, ok, lat, live_hit = self._probe_once()
                    self._target_reachable = live_hit
                    if not live_hit:
                        use_live = False
                        code, ok, lat = self._simulate_sample(active_label, elapsed, cfg)
                else:
                    code, ok, lat = self._simulate_sample(active_label, elapsed, cfg)

                sample = self._record_sample(code, ok, lat, elapsed, active_label)
                samples.append(sample)
                with self._lock:
                    if self._active_experiment and self._active_experiment.id == exp_id:
                        self._active_experiment.timeline = list(samples)
                time.sleep(1.0)
        except Exception as exc:
            logger.exception("Experiment %s failed: %s", exp_id, exc)
        finally:
            self.driver.recover(exp_id, req.fault_type, req.target_service)
            fallback_mttr = 3.0 if cfg.profile == "resilient" else float(req.duration_s)
            metrics = compute_metrics(samples, fallback_mttr_s=0.0 if any(not s.ok for s in samples) else 0.0)
            if metrics.failed_requests > 0 and metrics.mttr_s == 0.0:
                metrics.mttr_s = fallback_mttr
            advisor_report = analyze_recovery(exp_id, req.fault_type, req.target_service, cfg, metrics)

            with self._lock:
                exp = self._active_experiment
                if exp and exp.id == exp_id:
                    exp.status = "stopped" if exp.status == "stopped" else "completed"
                    exp.ended_at = _iso_now()
                    exp.timeline = samples
                    exp.metrics = metrics
                    exp.advisor = advisor_report
                    self.store.save_experiment(exp)
                    self._active_experiment = None

            LAST_RESILIENCE_SCORE.labels(fault_type=req.fault_type, profile=cfg.profile).set(metrics.resilience_score)
            LAST_MTTR_SECONDS.labels(fault_type=req.fault_type, profile=cfg.profile).set(metrics.mttr_s)
            ACTIVE_EXPERIMENT_FLAG.set(0)

    def build_comparison(self) -> dict[str, Any]:
        all_exps = [e for e in self.store.list_experiments(100) if e.metrics is not None]
        fault_types: list[FaultType] = [
            "pod_termination",
            "network_latency",
            "cpu_stress",
            "memory_stress",
            "db_outage",
        ]
        by_fault: list[dict[str, Any]] = []
        for ft in fault_types:
            base = next((e for e in all_exps if e.fault_type == ft and e.profile == "baseline"), None)
            res = next((e for e in all_exps if e.fault_type == ft and e.profile == "resilient"), None)
            if base or res:
                by_fault.append(
                    {
                        "fault_type": ft,
                        "baseline": base.metrics.model_dump() if base and base.metrics else None,
                        "resilient": res.metrics.model_dump() if res and res.metrics else None,
                        "baseline_id": base.id if base else None,
                        "resilient_id": res.id if res else None,
                        "score_delta": (
                            res.metrics.resilience_score - base.metrics.resilience_score
                            if base and res and base.metrics and res.metrics
                            else None
                        ),
                        "mttr_improvement_pct": (
                            round(((base.metrics.mttr_s - res.metrics.mttr_s) / base.metrics.mttr_s) * 100.0, 1)
                            if base and res and base.metrics and res.metrics and base.metrics.mttr_s > 0
                            else None
                        ),
                    }
                )

        def avg(items: list[float]) -> float:
            return round(sum(items) / len(items), 2) if items else 0.0

        base_exps = [e.metrics for e in all_exps if e.profile == "baseline" and e.metrics]
        res_exps = [e.metrics for e in all_exps if e.profile == "resilient" and e.metrics]

        return {
            "summary": {
                "baseline": {
                    "count": len(base_exps),
                    "avg_score": round(avg([m.resilience_score for m in base_exps])),
                    "avg_availability_pct": avg([m.availability_pct for m in base_exps]),
                    "avg_mttr_s": avg([m.mttr_s for m in base_exps]),
                    "avg_error_rate_pct": avg([m.error_rate_pct for m in base_exps]),
                },
                "resilient": {
                    "count": len(res_exps),
                    "avg_score": round(avg([m.resilience_score for m in res_exps])),
                    "avg_availability_pct": avg([m.availability_pct for m in res_exps]),
                    "avg_mttr_s": avg([m.mttr_s for m in res_exps]),
                    "avg_error_rate_pct": avg([m.error_rate_pct for m in res_exps]),
                },
            },
            "by_fault": by_fault,
        }

    def seed_demo_runs(self) -> list[ExperimentRecord]:
        """Insert a clearly tagged baseline vs resilient pair for instant exploration."""
        now = datetime.now(timezone.utc)
        scenarios: list[tuple[FaultType, str, list[tuple[int, bool, float]]]] = [
            (
                "pod_termination",
                "baseline",
                [(503, False, 420.0) if i < 15 else (200, True, 68.0) for i in range(20)],
            ),
            (
                "pod_termination",
                "resilient",
                [(503, False, 210.0) if i < 3 else (200, True, 44.0) for i in range(20)],
            ),
            (
                "network_latency",
                "baseline",
                [(504, False, 1420.0) if i in (2, 5, 7, 10, 12, 14) else (200, True, 610.0) for i in range(20)],
            ),
            (
                "network_latency",
                "resilient",
                [(200, True, 210.0 if i < 14 else 52.0) for i in range(20)],
            ),
            (
                "db_outage",
                "baseline",
                [(503, False, 460.0) if i < 16 else (200, True, 75.0) for i in range(20)],
            ),
            (
                "db_outage",
                "resilient",
                [(503, False, 220.0) if i < 2 else (200, True, 55.0) for i in range(20)],
            ),
        ]
        created: list[ExperimentRecord] = []
        for idx, (ft, profile, points) in enumerate(scenarios):
            cfg = PROFILE_PRESETS[profile].model_copy()
            started = (now - timedelta(minutes=(len(scenarios) - idx) * 6)).isoformat()
            ended = (now - timedelta(minutes=(len(scenarios) - idx) * 6 - 1)).isoformat()
            short_ft = ft.split("_")[0]
            exp_id = f"demo-{short_ft}-{profile[:3]}-{idx + 1}"
            samples: list[MetricSample] = []
            ok_so_far = 0
            for i, (code, ok, lat) in enumerate(points):
                if ok:
                    ok_so_far += 1
                avail = round((ok_so_far / (i + 1)) * 100.0, 2)
                samples.append(
                    MetricSample(
                        ts=(now - timedelta(seconds=20 - i)).isoformat(),
                        elapsed_s=float(i),
                        status_code=code,
                        ok=ok,
                        latency_ms=lat,
                        availability_pct=avail,
                        error_rate_pct=round(100.0 - avail, 2),
                        active_fault=ft if i < 16 else None,
                        profile=cfg.profile,
                    )
                )
            metrics = compute_metrics(samples)
            advisor = analyze_recovery(exp_id, ft, "order-api", cfg, metrics)
            rec = ExperimentRecord(
                id=exp_id,
                fault_type=ft,
                target_service="order-api",
                profile=cfg.profile,
                status="completed",
                driver=self.driver.name,
                duration_s=16,
                params={},
                started_at=started,
                ended_at=ended,
                config_snapshot=cfg,
                metrics=metrics,
                advisor=advisor,
                timeline=samples,
                chaos_mesh_yaml=self.driver.generate_chaos_mesh_yaml(exp_id, ft, "order-api", 16, {}),
                is_demo=True,
            )
            self.store.save_experiment(rec)
            created.append(rec)
        return created


orchestrator = ChaosOrchestrator()
