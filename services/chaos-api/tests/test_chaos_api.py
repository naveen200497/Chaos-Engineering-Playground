import os

os.environ["CHAOS_DB_PATH"] = "/tmp/test_chaos_api.db"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health_and_config_presets():
    assert client.get("/healthz").status_code == 200
    res = client.post("/api/config/preset/resilient")
    assert res.status_code == 200
    assert res.json()["replicas"] == 3
    assert res.json()["health_check_interval_s"] == 5

    res_base = client.post("/api/config/preset/baseline")
    assert res_base.status_code == 200
    assert res_base.json()["replicas"] == 1


def test_seed_demo_and_compare():
    seeded = client.post("/api/experiments/seed-demo")
    assert seeded.status_code == 200
    assert len(seeded.json()) >= 6

    comp = client.get("/api/compare")
    assert comp.status_code == 200
    summary = comp.json()["summary"]
    assert summary["resilient"]["avg_score"] > summary["baseline"]["avg_score"]

    latest = client.get("/api/advisor/latest")
    assert latest.status_code == 200
    assert latest.json()["report"] is not None
