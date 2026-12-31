from prometheus_client import Counter, Gauge, Histogram

REQUEST_COUNT = Counter(
    "order_api_requests_total",
    "Total HTTP requests handled by Order API",
    ["method", "endpoint", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "order_api_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

ORDERS_CREATED = Counter(
    "order_api_orders_created_total",
    "Total orders created successfully",
)

DB_QUERY_ERRORS = Counter(
    "order_api_db_errors_total",
    "Total database query errors encountered",
)

CACHE_HITS = Counter(
    "order_api_cache_hits_total",
    "Total Redis cache hits",
)

CACHE_MISSES = Counter(
    "order_api_cache_misses_total",
    "Total Redis cache misses",
)

RETRY_ATTEMPTS = Counter(
    "order_api_retry_attempts_total",
    "Total retry attempts performed on transient failures",
)

CIRCUIT_BREAKER_STATE = Gauge(
    "order_api_circuit_breaker_open",
    "1 when the database circuit breaker is open, 0 otherwise",
)

ACTIVE_FAULTS = Gauge(
    "order_api_active_faults",
    "Currently active injected fault indicators (1=active, 0=inactive)",
    ["fault_type"],
)

RESILIENCE_READY = Gauge(
    "order_api_ready",
    "1 if Order API readiness checks pass, 0 otherwise",
)

CPU_LOAD_FACTOR = Gauge(
    "order_api_simulated_cpu_load",
    "Current synthetic/active CPU stress factor (0-100)",
)

MEMORY_ALLOCATED_MB = Gauge(
    "order_api_allocated_fault_memory_mb",
    "Memory currently held by an active memory stress fault (MB)",
)
