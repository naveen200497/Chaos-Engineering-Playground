from app.models import MetricSample
from app.scoring import compute_metrics


def test_scoring_baseline_vs_resilient():
    base_samples = [
        MetricSample(
            ts="2026-01-01T00:00:00Z",
            elapsed_s=float(i),
            status_code=503 if i < 14 else 200,
            ok=i >= 14,
            latency_ms=420.0 if i < 14 else 55.0,
            availability_pct=0.0,
            error_rate_pct=100.0,
        )
        for i in range(20)
    ]
    res_samples = [
        MetricSample(
            ts="2026-01-01T00:00:00Z",
            elapsed_s=float(i),
            status_code=503 if i < 2 else 200,
            ok=i >= 2,
            latency_ms=190.0 if i < 2 else 45.0,
            availability_pct=90.0,
            error_rate_pct=10.0,
        )
        for i in range(20)
    ]

    base = compute_metrics(base_samples)
    res = compute_metrics(res_samples)

    assert base.mttr_s == 14.0
    assert res.mttr_s == 2.0
    assert base.availability_pct == 30.0
    assert res.availability_pct == 90.0
    assert res.resilience_score > base.resilience_score + 40
    assert res.grade in ("A", "B")
