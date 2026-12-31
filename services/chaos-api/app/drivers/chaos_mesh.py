"""Chaos Mesh CRD generator and optional Kubernetes API submitter."""

from __future__ import annotations

import logging
from typing import Any

import yaml

from ..models import FaultType
from .base import FaultDriver

logger = logging.getLogger("chaos-api.driver.chaos-mesh")


def render_chaos_mesh_crd(
    experiment_id: str,
    fault_type: FaultType,
    target_service: str,
    duration_s: int,
    params: dict[str, Any],
    namespace: str = "chaos-playground",
) -> str:
    safe_name = f"cep-{fault_type.replace('_', '-')}-{experiment_id[-6:].lower()}"
    duration = f"{duration_s}s"
    selector = {"namespaces": [namespace], "labelSelectors": {"app": target_service}}

    if fault_type == "pod_termination":
        crd = {
            "apiVersion": "chaos-mesh.org/v1alpha1",
            "kind": "PodChaos",
            "metadata": {"name": safe_name, "namespace": namespace},
            "spec": {
                "action": "pod-kill",
                "mode": "one",
                "selector": selector,
                "gracePeriod": 0,
            },
        }
    elif fault_type == "network_latency":
        latency_ms = int(params.get("latency_ms", 450))
        jitter_ms = int(params.get("jitter_ms", 80))
        crd = {
            "apiVersion": "chaos-mesh.org/v1alpha1",
            "kind": "NetworkChaos",
            "metadata": {"name": safe_name, "namespace": namespace},
            "spec": {
                "action": "delay",
                "mode": "all",
                "selector": selector,
                "delay": {"latency": f"{latency_ms}ms", "jitter": f"{jitter_ms}ms"},
                "duration": duration,
            },
        }
    elif fault_type == "cpu_stress":
        load = int(params.get("cpu_pct", 85))
        crd = {
            "apiVersion": "chaos-mesh.org/v1alpha1",
            "kind": "StressChaos",
            "metadata": {"name": safe_name, "namespace": namespace},
            "spec": {
                "mode": "one",
                "selector": selector,
                "stressors": {"cpu": {"workers": 2, "load": load}},
                "duration": duration,
            },
        }
    elif fault_type == "memory_stress":
        mem_mb = int(params.get("memory_mb", 64))
        crd = {
            "apiVersion": "chaos-mesh.org/v1alpha1",
            "kind": "StressChaos",
            "metadata": {"name": safe_name, "namespace": namespace},
            "spec": {
                "mode": "one",
                "selector": selector,
                "stressors": {"memory": {"workers": 1, "size": f"{mem_mb}MB"}},
                "duration": duration,
            },
        }
    else:  # db_outage
        crd = {
            "apiVersion": "chaos-mesh.org/v1alpha1",
            "kind": "NetworkChaos",
            "metadata": {"name": safe_name, "namespace": namespace},
            "spec": {
                "action": "partition",
                "mode": "all",
                "selector": selector,
                "direction": "to",
                "target": {
                    "mode": "all",
                    "selector": {"namespaces": [namespace], "labelSelectors": {"app": "postgres"}},
                },
                "duration": duration,
            },
        }
    return yaml.safe_dump(crd, sort_keys=False)


class ChaosMeshDriver(FaultDriver):
    """Applies Chaos Mesh CRDs directly when running inside AKS / k3s."""

    name = "chaos-mesh"

    def __init__(self, namespace: str = "chaos-playground") -> None:
        self.namespace = namespace

    def _custom_api(self):
        from kubernetes import client, config  # optional dependency inside K8s image

        try:
            config.load_incluster_config()
        except Exception:
            config.load_kube_config()
        return client.CustomObjectsApi()

    def _plural_for(self, fault_type: FaultType) -> str:
        if fault_type == "pod_termination":
            return "podchaos"
        if fault_type in ("network_latency", "db_outage"):
            return "networkchaos"
        return "stresschaos"

    def inject(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        rendered = self.generate_chaos_mesh_yaml(experiment_id, fault_type, target_service, duration_s, params)
        body = yaml.safe_load(rendered)
        api = self._custom_api()
        plural = self._plural_for(fault_type)
        api.create_namespaced_custom_object(
            group="chaos-mesh.org",
            version="v1alpha1",
            namespace=self.namespace,
            plural=plural,
            body=body,
        )
        logger.info("Submitted Chaos Mesh %s/%s", plural, body["metadata"]["name"])
        return {"crd_name": body["metadata"]["name"], "plural": plural, "namespace": self.namespace}

    def recover(self, experiment_id: str, fault_type: FaultType, target_service: str) -> None:
        safe_name = f"cep-{fault_type.replace('_', '-')}-{experiment_id[-6:].lower()}"
        plural = self._plural_for(fault_type)
        try:
            api = self._custom_api()
            api.delete_namespaced_custom_object(
                group="chaos-mesh.org",
                version="v1alpha1",
                namespace=self.namespace,
                plural=plural,
                name=safe_name,
            )
        except Exception as exc:
            logger.warning("Could not delete Chaos Mesh resource %s: %s", safe_name, exc)

    def generate_chaos_mesh_yaml(
        self,
        experiment_id: str,
        fault_type: FaultType,
        target_service: str,
        duration_s: int,
        params: dict[str, Any],
    ) -> str:
        return render_chaos_mesh_crd(experiment_id, fault_type, target_service, duration_s, params, self.namespace)
