"""Target Order API microservice with Prometheus telemetry and chaos fault hooks."""

from __future__ import annotations

import logging
import random
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from .cache import cache
from .config import settings
from .db import SEED_PRODUCTS, repo
from .fault_state import fault_controller
from .metrics import (
    ORDERS_CREATED,
    REQUEST_COUNT,
    REQUEST_LATENCY,
    RESILIENCE_READY,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("order-api")


class OrderCreate(BaseModel):
    product_id: str = Field(..., examples=["prod-1"])
    quantity: int = Field(1, ge=1, le=50)
    customer: str = Field("demo@cloudshop.dev", min_length=3, max_length=120)


class FaultInjectRequest(BaseModel):
    fault_type: str
    duration_s: float = Field(30.0, ge=1.0, le=600.0)
    params: dict[str, Any] = Field(default_factory=dict)


class ResilienceConfigUpdate(BaseModel):
    resilience_profile: str | None = None
    replicas: int | None = Field(None, ge=1, le=20)
    health_check_interval_s: int | None = Field(None, ge=0, le=120)
    liveness_probe_enabled: bool | None = None
    readiness_probe_enabled: bool | None = None
    hpa_enabled: bool | None = None
    hpa_min_replicas: int | None = Field(None, ge=1, le=20)
    hpa_max_replicas: int | None = Field(None, ge=1, le=30)
    cpu_limit_millicores: int | None = Field(None, ge=100, le=4000)
    memory_limit_mb: int | None = Field(None, ge=128, le=8192)
    retry_enabled: bool | None = None
    max_retries: int | None = Field(None, ge=0, le=10)
    timeout_ms: int | None = Field(None, ge=100, le=30000)
    circuit_breaker_enabled: bool | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    cache.connect()
    repo.init_schema()
    RESILIENCE_READY.set(1)
    logger.info("Order API started in %s profile", settings.resilience_profile)
    yield
    fault_controller.clear()


app = FastAPI(title="CloudShop Order API", version=settings.version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def observability_and_chaos_middleware(request: Request, call_next):
    path = request.url.path
    # Never block Prometheus scraping or chaos control plane endpoints
    bypass = path in ("/metrics",) or path.startswith("/internal/chaos") or path.startswith("/internal/config")
    start = time.perf_counter()

    if not bypass:
        snap = fault_controller.snapshot()
        if snap["pod_down"]:
            RESILIENCE_READY.set(0)
            REQUEST_COUNT.labels(request.method, path, "503").inc()
            return Response(
                content='{"detail":"Service unavailable (pod terminated / restarting)"}',
                status_code=503,
                media_type="application/json",
            )
        if snap["latency_ms"] > 0:
            jitter = random.randint(-snap["jitter_ms"], snap["jitter_ms"]) if snap["jitter_ms"] > 0 else 0
            delay_s = max(0.0, (snap["latency_ms"] + jitter) / 1000.0)
            time.sleep(delay_s)
        if snap["cpu_stress_pct"] >= 60:
            # Reflect queueing delay under CPU saturation
            time.sleep((snap["cpu_stress_pct"] - 50) * 0.004)
        if snap["error_injection_rate"] > 0 and path.startswith("/api/"):
            if random.random() < snap["error_injection_rate"]:
                REQUEST_COUNT.labels(request.method, path, "500").inc()
                return Response(
                    content='{"detail":"Injected transient 500 error"}',
                    status_code=500,
                    media_type="application/json",
                )

    response = await call_next(request)
    elapsed = time.perf_counter() - start
    if not path.startswith("/internal/"):
        REQUEST_COUNT.labels(request.method, path, str(response.status_code)).inc()
        REQUEST_LATENCY.labels(request.method, path).observe(elapsed)
    return response


def current_config_dict() -> dict[str, Any]:
    return {
        "resilience_profile": settings.resilience_profile,
        "replicas": settings.replicas,
        "health_check_interval_s": settings.health_check_interval_s,
        "liveness_probe_enabled": settings.liveness_probe_enabled,
        "readiness_probe_enabled": settings.readiness_probe_enabled,
        "hpa_enabled": settings.hpa_enabled,
        "hpa_min_replicas": settings.hpa_min_replicas,
        "hpa_max_replicas": settings.hpa_max_replicas,
        "cpu_limit_millicores": settings.cpu_limit_millicores,
        "memory_limit_mb": settings.memory_limit_mb,
        "retry_enabled": settings.retry_enabled,
        "max_retries": settings.max_retries,
        "timeout_ms": settings.timeout_ms,
        "circuit_breaker_enabled": settings.circuit_breaker_enabled,
    }


@app.get("/healthz")
def healthz():
    snap = fault_controller.snapshot()
    if snap["pod_down"]:
        RESILIENCE_READY.set(0)
        raise HTTPException(status_code=503, detail="Pod down")
    return {
        "status": "ok",
        "service": settings.app_name,
        "pod": settings.pod_name,
        "profile": settings.resilience_profile,
    }


@app.get("/readyz")
def readyz():
    snap = fault_controller.snapshot()
    if snap["pod_down"]:
        RESILIENCE_READY.set(0)
        raise HTTPException(status_code=503, detail="Pod restarting")
    db_ok = repo.ping()
    redis_ok = cache.ping()
    if not db_ok and not settings.circuit_breaker_enabled:
        RESILIENCE_READY.set(0)
        raise HTTPException(status_code=503, detail="PostgreSQL unreachable")
    RESILIENCE_READY.set(1)
    return {
        "status": "ready" if db_ok else "degraded",
        "postgres": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "down",
        "circuit_breaker_open": repo.circuit_breaker.is_open(),
        "profile": settings.resilience_profile,
    }


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/products")
def list_products():
    return {"items": SEED_PRODUCTS, "profile": settings.resilience_profile}


@app.get("/api/orders")
def list_orders():
    cached = cache.get_json("orders:recent")
    try:
        orders = repo.list_orders(limit=50)
        cache.set_json("orders:recent", orders)
        return {"items": orders, "source": "postgres", "profile": settings.resilience_profile}
    except Exception as exc:
        if settings.resilience_profile == "resilient" and cached is not None:
            # Graceful fallback to cached read snapshot when DB is degraded
            return {
                "items": cached,
                "source": "redis-stale-fallback",
                "degraded": True,
                "warning": str(exc),
                "profile": settings.resilience_profile,
            }
        raise HTTPException(status_code=503, detail=f"Order database error: {exc}") from exc


@app.post("/api/orders", status_code=201)
def create_order(payload: OrderCreate):
    try:
        order = repo.create_order(
            product_id=payload.product_id,
            quantity=payload.quantity,
            customer=payload.customer,
        )
        cache.invalidate("orders:recent")
        ORDERS_CREATED.inc()
        return {"order": order, "profile": settings.resilience_profile}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Failed to persist order: {exc}") from exc


@app.get("/api/status")
def service_status():
    return {
        "service": settings.app_name,
        "pod": settings.pod_name,
        "config": current_config_dict(),
        "dependencies": {
            "postgres": "up" if repo.ping() else "down",
            "redis": "up" if cache.ping() else "down",
        },
        "faults": fault_controller.snapshot(),
        "circuit_breaker_open": repo.circuit_breaker.is_open(),
    }


@app.get("/internal/config")
def get_config():
    return current_config_dict()


@app.put("/internal/config")
def update_config(update: ResilienceConfigUpdate):
    data = update.model_dump(exclude_none=True)
    for key, value in data.items():
        setattr(settings, key, value)
    if data.get("circuit_breaker_enabled") is False:
        repo.circuit_breaker.reset()
    return current_config_dict()


@app.get("/internal/chaos/state")
def get_chaos_state():
    return fault_controller.snapshot()


@app.post("/internal/chaos/inject")
def inject_chaos(req: FaultInjectRequest):
    if not settings.chaos_hooks_enabled:
        raise HTTPException(status_code=403, detail="Chaos hooks are disabled")
    try:
        state = fault_controller.inject(req.fault_type, req.duration_s, req.params)
        return {"status": "injected", "fault_type": req.fault_type, "state": state}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/internal/chaos/clear")
def clear_chaos(fault_type: str | None = None):
    state = fault_controller.clear(fault_type)
    repo.circuit_breaker.reset()
    RESILIENCE_READY.set(1)
    return {"status": "cleared", "state": state}
