import os

os.environ["USE_IN_MEMORY_FALLBACK"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.fault_state import fault_controller  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_health_and_products():
    fault_controller.clear()
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    prod = client.get("/api/products")
    assert prod.status_code == 200
    assert len(prod.json()["items"]) == 4


def test_create_and_list_orders():
    fault_controller.clear()
    create = client.post("/api/orders", json={"product_id": "prod-1", "quantity": 2, "customer": "test@example.com"})
    assert create.status_code == 201
    assert create.json()["order"]["total_price"] == 298.0

    listed = client.get("/api/orders")
    assert listed.status_code == 200
    assert any(o["customer"] == "test@example.com" for o in listed.json()["items"])


def test_db_outage_and_resilient_stale_cache():
    fault_controller.clear()
    client.put("/internal/config", json={"resilience_profile": "baseline", "retry_enabled": False})
    assert client.get("/api/orders").status_code == 200  # warm cache

    client.post("/internal/chaos/inject", json={"fault_type": "db_outage", "duration_s": 10})
    assert client.get("/api/orders").status_code == 503

    client.put("/internal/config", json={"resilience_profile": "resilient"})
    res = client.get("/api/orders")
    assert res.status_code == 200
    assert res.json()["source"] == "redis-stale-fallback"
    fault_controller.clear()


def test_pod_termination_hook():
    fault_controller.clear()
    client.post("/internal/chaos/inject", json={"fault_type": "pod_termination", "duration_s": 10})
    assert client.get("/healthz").status_code == 503
    client.post("/internal/chaos/clear")
    assert client.get("/healthz").status_code == 200
