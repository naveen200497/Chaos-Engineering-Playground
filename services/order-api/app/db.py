"""PostgreSQL repository with retry, timeout, and circuit-breaker support."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from .config import settings
from .fault_state import fault_controller
from .metrics import CIRCUIT_BREAKER_STATE, DB_QUERY_ERRORS, RETRY_ATTEMPTS

logger = logging.getLogger("order-api.db")

SEED_PRODUCTS = [
    {"id": "prod-1", "name": "Cloud Mesh Router", "category": "Networking", "price": 149.00, "stock": 42},
    {"id": "prod-2", "name": "Kubernetes Node Kit", "category": "Compute", "price": 299.00, "stock": 18},
    {"id": "prod-3", "name": "Telemetry Collector Pro", "category": "Observability", "price": 89.00, "stock": 64},
    {"id": "prod-4", "name": "Zero-Trust Gateway", "category": "Security", "price": 199.00, "stock": 25},
]


class CircuitBreaker:
    def __init__(self, threshold: int = 5, reset_timeout_s: float = 10.0) -> None:
        self._lock = threading.Lock()
        self.threshold = threshold
        self.reset_timeout_s = reset_timeout_s
        self.failure_count = 0
        self.opened_at: float | None = None

    def allow_request(self) -> bool:
        with self._lock:
            if self.opened_at is None:
                return True
            if time.monotonic() - self.opened_at >= self.reset_timeout_s:
                # Half-open: permit probe
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self.failure_count = 0
            self.opened_at = None
            CIRCUIT_BREAKER_STATE.set(0)

    def record_failure(self) -> None:
        with self._lock:
            self.failure_count += 1
            if self.failure_count >= self.threshold:
                self.opened_at = time.monotonic()
                CIRCUIT_BREAKER_STATE.set(1)

    def is_open(self) -> bool:
        with self._lock:
            if self.opened_at is None:
                return False
            if time.monotonic() - self.opened_at >= self.reset_timeout_s:
                return False
            return True

    def reset(self) -> None:
        with self._lock:
            self.failure_count = 0
            self.opened_at = None
            CIRCUIT_BREAKER_STATE.set(0)


class OrderRepository:
    def __init__(self) -> None:
        self._conn = None
        self._lock = threading.Lock()
        self._memory_orders: list[dict[str, Any]] = [
            {
                "id": "ord-seed-1001",
                "product_id": "prod-1",
                "product_name": "Cloud Mesh Router",
                "quantity": 2,
                "unit_price": 149.00,
                "total_price": 298.00,
                "status": "confirmed",
                "customer": "demo@cloudshop.dev",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ]
        self.circuit_breaker = CircuitBreaker(
            threshold=settings.circuit_breaker_threshold,
            reset_timeout_s=settings.circuit_breaker_reset_s,
        )

    def _connect(self):
        if settings.use_in_memory_fallback:
            return None
        if self._conn is not None and not self._conn.closed:
            return self._conn
        conn = psycopg2.connect(
            settings.database_url,
            connect_timeout=max(1, int(settings.timeout_ms / 1000)),
        )
        conn.autocommit = True
        self._conn = conn
        return conn

    def init_schema(self) -> bool:
        if settings.use_in_memory_fallback:
            return True
        try:
            with self._lock:
                conn = self._connect()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS orders (
                            id TEXT PRIMARY KEY,
                            product_id TEXT NOT NULL,
                            product_name TEXT NOT NULL,
                            quantity INTEGER NOT NULL,
                            unit_price DOUBLE PRECISION NOT NULL,
                            total_price DOUBLE PRECISION NOT NULL,
                            status TEXT NOT NULL,
                            customer TEXT NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        );
                        """
                    )
                    cur.execute("SELECT COUNT(*) FROM orders;")
                    count = cur.fetchone()[0]
                    if count == 0:
                        seed = self._memory_orders[0]
                        cur.execute(
                            """
                            INSERT INTO orders
                            (id, product_id, product_name, quantity, unit_price, total_price, status, customer)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                seed["id"],
                                seed["product_id"],
                                seed["product_name"],
                                seed["quantity"],
                                seed["unit_price"],
                                seed["total_price"],
                                seed["status"],
                                seed["customer"],
                            ),
                        )
            logger.info("PostgreSQL schema initialized")
            return True
        except Exception as exc:
            logger.warning("Could not initialize PostgreSQL schema: %s", exc)
            return False

    def _execute_with_resilience(self, op_fn):
        self.circuit_breaker.threshold = settings.circuit_breaker_threshold
        self.circuit_breaker.reset_timeout_s = settings.circuit_breaker_reset_s

        if settings.circuit_breaker_enabled and not self.circuit_breaker.allow_request():
            DB_QUERY_ERRORS.inc()
            raise ConnectionError("Database circuit breaker is OPEN (fast-fail active)")

        attempts = (settings.max_retries + 1) if settings.retry_enabled else 1
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                snap = fault_controller.snapshot()
                if snap["db_outage"]:
                    raise ConnectionError("PostgreSQL connection refused (simulated db_outage)")
                result = op_fn()
                self.circuit_breaker.record_success()
                return result
            except Exception as exc:
                last_exc = exc
                DB_QUERY_ERRORS.inc()
                self.circuit_breaker.record_failure()
                if attempt + 1 < attempts:
                    RETRY_ATTEMPTS.inc()
                    time.sleep(min(0.4, 0.1 * (2**attempt)))
        assert last_exc is not None
        raise last_exc

    def list_orders(self, limit: int = 50) -> list[dict[str, Any]]:
        def op():
            if settings.use_in_memory_fallback:
                return list(self._memory_orders[:limit])
            with self._lock:
                conn = self._connect()
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        """
                        SELECT id, product_id, product_name, quantity, unit_price,
                               total_price, status, customer, created_at
                        FROM orders
                        ORDER BY created_at DESC
                        LIMIT %s
                        """,
                        (limit,),
                    )
                    rows = cur.fetchall()
                    return [
                        {
                            **dict(r),
                            "created_at": r["created_at"].isoformat()
                            if hasattr(r["created_at"], "isoformat")
                            else str(r["created_at"]),
                        }
                        for r in rows
                    ]

        return self._execute_with_resilience(op)

    def create_order(self, product_id: str, quantity: int, customer: str) -> dict[str, Any]:
        product = next((p for p in SEED_PRODUCTS if p["id"] == product_id), None)
        if not product:
            raise KeyError(f"Product {product_id} not found")

        order = {
            "id": f"ord-{uuid.uuid4().hex[:8]}",
            "product_id": product["id"],
            "product_name": product["name"],
            "quantity": quantity,
            "unit_price": product["price"],
            "total_price": round(product["price"] * quantity, 2),
            "status": "confirmed",
            "customer": customer,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        def op():
            if settings.use_in_memory_fallback:
                self._memory_orders.insert(0, order)
                return order
            with self._lock:
                conn = self._connect()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO orders
                        (id, product_id, product_name, quantity, unit_price, total_price, status, customer)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            order["id"],
                            order["product_id"],
                            order["product_name"],
                            order["quantity"],
                            order["unit_price"],
                            order["total_price"],
                            order["status"],
                            order["customer"],
                        ),
                    )
            return order

        return self._execute_with_resilience(op)

    def ping(self) -> bool:
        snap = fault_controller.snapshot()
        if snap["db_outage"]:
            return False
        if settings.use_in_memory_fallback:
            return True
        try:
            with self._lock:
                conn = self._connect()
                with conn.cursor() as cur:
                    cur.execute("SELECT 1;")
                    cur.fetchone()
            return True
        except Exception:
            self._conn = None
            return False


repo = OrderRepository()
