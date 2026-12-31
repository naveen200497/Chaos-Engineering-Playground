from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

FaultType = Literal[
    "pod_termination",
    "network_latency",
    "cpu_stress",
    "memory_stress",
    "db_outage",
]

ProfileName = Literal["baseline", "resilient"]


class ResilienceConfig(BaseModel):
    profile: ProfileName = "baseline"
    replicas: int = Field(1, ge=1, le=20)
    health_check_interval_s: int = Field(0, ge=0, le=120)
    liveness_probe_enabled: bool = False
    readiness_probe_enabled: bool = False
    hpa_enabled: bool = False
    hpa_min_replicas: int = Field(1, ge=1, le=20)
    hpa_max_replicas: int = Field(1, ge=1, le=30)
    cpu_limit_millicores: int = Field(250, ge=100, le=4000)
    memory_limit_mb: int = Field(256, ge=128, le=8192)
    retry_enabled: bool = False
    max_retries: int = Field(0, ge=0, le=10)
    timeout_ms: int = Field(5000, ge=100, le=30000)
    circuit_breaker_enabled: bool = False


class ExperimentCreate(BaseModel):
    fault_type: FaultType
    duration_s: int = Field(18, ge=5, le=120)
    target_service: str = "order-api"
    params: dict[str, Any] = Field(default_factory=dict)


class MetricSample(BaseModel):
    ts: str
    elapsed_s: float
    status_code: int
    ok: bool
    latency_ms: float
    availability_pct: float
    error_rate_pct: float
    active_fault: str | None = None
    profile: ProfileName = "baseline"


class ExperimentMetrics(BaseModel):
    total_requests: int
    failed_requests: int
    availability_pct: float
    error_rate_pct: float
    mttr_s: float
    p95_latency_ms: float
    avg_latency_ms: float
    resilience_score: int
    grade: str


class AdvisorSuggestion(BaseModel):
    parameter: str
    current: str
    suggested: str
    reason: str
    impact: Literal["high", "medium", "low"]
    estimated_mttr_saving_s: float


class AdvisorReport(BaseModel):
    experiment_id: str
    fault_type: FaultType
    profile: ProfileName
    observed_mttr_s: float
    estimated_mttr_s: float
    mttr_reduction_pct: float
    severity: Literal["critical", "warning", "healthy"]
    summary: str
    likely_causes: list[str]
    suggestions: list[AdvisorSuggestion]
    kubernetes_patch_yaml: str


class ExperimentRecord(BaseModel):
    id: str
    fault_type: FaultType
    target_service: str
    profile: ProfileName
    status: Literal["running", "completed", "stopped", "failed"]
    driver: str
    duration_s: int
    params: dict[str, Any]
    started_at: str
    ended_at: str | None = None
    config_snapshot: ResilienceConfig
    metrics: ExperimentMetrics | None = None
    advisor: AdvisorReport | None = None
    timeline: list[MetricSample] = Field(default_factory=list)
    chaos_mesh_yaml: str | None = None
    is_demo: bool = False


class ProfilePresetResponse(BaseModel):
    active: ResilienceConfig
    presets: dict[str, ResilienceConfig]
