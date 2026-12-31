"""Abstract fault injection driver interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import FaultType


class FaultDriver(ABC):
    name: str = "base"

    @abstractmethod
    def inject(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Inject a controlled fault and return driver metadata."""

    @abstractmethod
    def recover(self, experiment_id: str, fault_type: FaultType, target_service: str) -> None:
        """Stop/clean up an active fault."""

    @abstractmethod
    def generate_chaos_mesh_yaml(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> str:
        """Render the equivalent Chaos Mesh CRD YAML for AKS/k3s."""
