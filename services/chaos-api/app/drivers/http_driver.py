"""HTTP fault-hook driver targeting Order API's /internal/chaos endpoints (local/Compose)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..models import FaultType
from .base import FaultDriver
from .chaos_mesh import render_chaos_mesh_crd

logger = logging.getLogger("chaos-api.driver.http")


class HttpFaultDriver(FaultDriver):
    name = "http-hooks"

    def __init__(self, target_base_url: str) -> None:
        self.target_base_url = target_base_url.rstrip("/")

    def inject(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        payload = {"fault_type": fault_type, "duration_s": float(duration_s), "params": params}
        try:
            with httpx.Client(timeout=4.0) as client:
                res = client.post(f"{self.target_base_url}/internal/chaos/inject", json=payload)
                res.raise_for_status()
                return {"mode": "live-http", "response": res.json()}
        except Exception as exc:
            logger.warning("Target unreachable for HTTP fault hook (%s); orchestrator will fall back to simulated telemetry", exc)
            return {"mode": "simulated-fallback", "warning": str(exc)}

    def recover(self, experiment_id: str, fault_type: FaultType, target_service: str) -> None:
        try:
            with httpx.Client(timeout=4.0) as client:
                client.post(f"{self.target_base_url}/internal/chaos/clear", params={"fault_type": fault_type})
        except Exception as exc:
            logger.warning("Recover HTTP hook skipped: %s", exc)

    def push_config(self, config_payload: dict[str, Any]) -> bool:
        try:
            with httpx.Client(timeout=3.0) as client:
                res = client.put(f"{self.target_base_url}/internal/config", json=config_payload)
                return res.status_code == 200
        except Exception:
            return False

    def generate_chaos_mesh_yaml(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> str:
        return render_chaos_mesh_crd(experiment_id, fault_type, target_service, duration_s, params)
