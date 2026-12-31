from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Order API"
    version: str = "1.0.0"
    pod_name: str = "order-api-local"

    # Backing stores
    database_url: str = "postgresql://chaos:chaospass@postgres:5432/orders_db"
    redis_url: str = "redis://redis:6379/0"
    cache_ttl_seconds: int = 30

    # Resilience configuration (toggled between baseline and resilient profiles)
    resilience_profile: str = "baseline"  # "baseline" | "resilient"
    replicas: int = 1
    health_check_interval_s: int = 0  # 0 means disabled
    liveness_probe_enabled: bool = False
    readiness_probe_enabled: bool = False
    hpa_enabled: bool = False
    hpa_min_replicas: int = 1
    hpa_max_replicas: int = 1
    cpu_limit_millicores: int = 250
    memory_limit_mb: int = 256
    retry_enabled: bool = False
    max_retries: int = 0
    timeout_ms: int = 5000
    circuit_breaker_enabled: bool = False
    circuit_breaker_threshold: int = 5
    circuit_breaker_reset_s: float = 10.0

    # Allow chaos fault endpoints (should only be enabled in playground environments)
    chaos_hooks_enabled: bool = True
    use_in_memory_fallback: bool = False

    class Config:
        env_prefix = ""
        case_sensitive = False


settings = Settings()
