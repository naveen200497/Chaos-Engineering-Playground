"""Thread-safe active fault injection state for Chaos Playground hooks."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .metrics import ACTIVE_FAULTS, CPU_LOAD_FACTOR, MEMORY_ALLOCATED_MB


@dataclass
class FaultState:
    latency_ms: int = 0
    jitter_ms: int = 0
    cpu_stress_pct: int = 0
    memory_stress_mb: int = 0
    db_outage: bool = False
    pod_down: bool = False
    pod_recover_at: float = 0.0
    error_injection_rate: float = 0.0
    fault_expires_at: dict[str, float] = field(default_factory=dict)


class FaultController:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = FaultState()
        self._memory_ballast: list[bytearray] = []
        self._cpu_stop = threading.Event()
        self._cpu_threads: list[threading.Thread] = []

    def _expire_locked(self) -> None:
        now = time.monotonic()
        expired = [k for k, ts in self._state.fault_expires_at.items() if ts <= now]
        for fault_type in expired:
            self._clear_locked(fault_type)
            self._state.fault_expires_at.pop(fault_type, None)
        if self._state.pod_down and self._state.pod_recover_at and now >= self._state.pod_recover_at:
            self._state.pod_down = False
            self._state.pod_recover_at = 0.0
            ACTIVE_FAULTS.labels(fault_type="pod_termination").set(0)

    def _stop_cpu_workers(self) -> None:
        self._cpu_stop.set()
        for thread in self._cpu_threads:
            thread.join(timeout=0.5)
        self._cpu_threads.clear()
        self._cpu_stop = threading.Event()

    def _start_cpu_worker(self, intensity_pct: int) -> None:
        self._stop_cpu_workers()
        if intensity_pct <= 0:
            return
        duty = max(0.05, min(0.95, intensity_pct / 100.0))
        cycle = 0.1
        stop_event = self._cpu_stop

        def worker() -> None:
            while not stop_event.is_set():
                start = time.monotonic()
                busy_until = start + cycle * duty
                x = 0.0
                while time.monotonic() < busy_until and not stop_event.is_set():
                    x += 1.0001 * 0.9999
                remaining = cycle - (time.monotonic() - start)
                if remaining > 0:
                    stop_event.wait(remaining)

        thread = threading.Thread(target=worker, daemon=True, name="chaos-cpu-stress")
        self._cpu_threads.append(thread)
        thread.start()

    def _clear_locked(self, fault_type: str) -> None:
        if fault_type == "network_latency":
            self._state.latency_ms = 0
            self._state.jitter_ms = 0
            ACTIVE_FAULTS.labels(fault_type="network_latency").set(0)
        elif fault_type == "cpu_stress":
            self._state.cpu_stress_pct = 0
            self._stop_cpu_workers()
            CPU_LOAD_FACTOR.set(0)
            ACTIVE_FAULTS.labels(fault_type="cpu_stress").set(0)
        elif fault_type == "memory_stress":
            self._state.memory_stress_mb = 0
            self._memory_ballast.clear()
            MEMORY_ALLOCATED_MB.set(0)
            ACTIVE_FAULTS.labels(fault_type="memory_stress").set(0)
        elif fault_type == "db_outage":
            self._state.db_outage = False
            ACTIVE_FAULTS.labels(fault_type="db_outage").set(0)
        elif fault_type == "pod_termination":
            self._state.pod_down = False
            self._state.pod_recover_at = 0.0
            ACTIVE_FAULTS.labels(fault_type="pod_termination").set(0)
        elif fault_type == "error_injection":
            self._state.error_injection_rate = 0.0
            ACTIVE_FAULTS.labels(fault_type="error_injection").set(0)

    def inject(
        self,
        fault_type: str,
        duration_s: float = 30.0,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        with self._lock:
            now = time.monotonic()
            if fault_type == "network_latency":
                self._state.latency_ms = int(params.get("latency_ms", 450))
                self._state.jitter_ms = int(params.get("jitter_ms", 80))
                self._state.fault_expires_at[fault_type] = now + duration_s
                ACTIVE_FAULTS.labels(fault_type="network_latency").set(1)
            elif fault_type == "cpu_stress":
                pct = max(10, min(100, int(params.get("cpu_pct", 85))))
                self._state.cpu_stress_pct = pct
                self._state.fault_expires_at[fault_type] = now + duration_s
                self._start_cpu_worker(pct)
                CPU_LOAD_FACTOR.set(pct)
                ACTIVE_FAULTS.labels(fault_type="cpu_stress").set(1)
            elif fault_type == "memory_stress":
                mb = max(8, min(128, int(params.get("memory_mb", 64))))
                self._memory_ballast.clear()
                self._memory_ballast.append(bytearray(mb * 1024 * 1024))
                self._state.memory_stress_mb = mb
                self._state.fault_expires_at[fault_type] = now + duration_s
                MEMORY_ALLOCATED_MB.set(mb)
                ACTIVE_FAULTS.labels(fault_type="memory_stress").set(1)
            elif fault_type == "db_outage":
                self._state.db_outage = True
                self._state.fault_expires_at[fault_type] = now + duration_s
                ACTIVE_FAULTS.labels(fault_type="db_outage").set(1)
            elif fault_type == "pod_termination":
                downtime_s = float(params.get("downtime_s", duration_s))
                self._state.pod_down = True
                self._state.pod_recover_at = now + downtime_s
                self._state.fault_expires_at[fault_type] = now + downtime_s
                ACTIVE_FAULTS.labels(fault_type="pod_termination").set(1)
            elif fault_type == "error_injection":
                rate = max(0.0, min(1.0, float(params.get("error_rate", 0.5))))
                self._state.error_injection_rate = rate
                self._state.fault_expires_at[fault_type] = now + duration_s
                ACTIVE_FAULTS.labels(fault_type="error_injection").set(1)
            else:
                raise ValueError(f"Unsupported fault type: {fault_type}")
            return self._snapshot_locked()

    def clear(self, fault_type: str | None = None) -> dict[str, Any]:
        with self._lock:
            if fault_type:
                self._clear_locked(fault_type)
                self._state.fault_expires_at.pop(fault_type, None)
            else:
                for key in (
                    "network_latency",
                    "cpu_stress",
                    "memory_stress",
                    "db_outage",
                    "pod_termination",
                    "error_injection",
                ):
                    self._clear_locked(key)
                self._state.fault_expires_at.clear()
            return self._snapshot_locked()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._expire_locked()
            return self._snapshot_locked()

    def _snapshot_locked(self) -> dict[str, Any]:
        now = time.monotonic()
        active = {
            k: round(max(0.0, ts - now), 1)
            for k, ts in self._state.fault_expires_at.items()
            if ts > now
        }
        return {
            "latency_ms": self._state.latency_ms,
            "jitter_ms": self._state.jitter_ms,
            "cpu_stress_pct": self._state.cpu_stress_pct,
            "memory_stress_mb": self._state.memory_stress_mb,
            "db_outage": self._state.db_outage,
            "pod_down": self._state.pod_down,
            "error_injection_rate": self._state.error_injection_rate,
            "active_faults_remaining_s": active,
        }


fault_controller = FaultController()
