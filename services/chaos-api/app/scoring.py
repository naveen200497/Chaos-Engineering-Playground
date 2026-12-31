"""Quantitative resilience scoring: availability (%), MTTR (s), error rate (%), score (0-100)."""

from __future__ import annotations

import math

from .models import ExperimentMetrics, MetricSample


def compute_metrics(samples: list[MetricSample], fallback_mttr_s: float = 0.0) -> ExperimentMetrics:
    if not samples:
        return ExperimentMetrics(
            total_requests=0,
            failed_requests=0,
            availability_pct=100.0,
            error_rate_pct=0.0,
            mttr_s=0.0,
            p95_latency_ms=0.0,
            avg_latency_ms=0.0,
            resilience_score=100,
            grade="A",
        )

    total = len(samples)
    failed = sum(1 for s in samples if not s.ok)
    availability_pct = round(((total - failed) / total) * 100.0, 2)
    error_rate_pct = round((failed / total) * 100.0, 2)

    latencies = sorted(s.latency_ms for s in samples)
    avg_latency_ms = round(sum(latencies) / total, 1)
    p95_idx = min(total - 1, max(0, math.ceil(0.95 * total) - 1))
    p95_latency_ms = round(latencies[p95_idx], 1)

    # Calculate MTTR from contiguous outage windows (failure start -> first recovery OK)
    recovery_durations: list[float] = []
    outage_start: float | None = None
    for sample in samples:
        if not sample.ok and outage_start is None:
            outage_start = sample.elapsed_s
        elif sample.ok and outage_start is not None:
            recovery_durations.append(max(0.5, sample.elapsed_s - outage_start))
            outage_start = None
    if outage_start is not None:
        recovery_durations.append(max(fallback_mttr_s, samples[-1].elapsed_s - outage_start))

    if recovery_durations:
        mttr_s = round(sum(recovery_durations) / len(recovery_durations), 1)
    else:
        mttr_s = round(fallback_mttr_s, 1)

    # Weighted Resilience Score (0-100):
    # - 45% Availability
    # - 30% Recovery speed (MTTR target <= 3s gets full points; >= 35s gets 0)
    # - 15% Error rate inverse
    # - 10% Latency stability (P95 <= 150ms full points; >= 1500ms gets 0)
    avail_component = (availability_pct / 100.0) * 45.0
    mttr_penalty = min(1.0, max(0.0, (mttr_s - 2.0) / 33.0))
    mttr_component = (1.0 - mttr_penalty) * 30.0
    err_component = max(0.0, (1.0 - error_rate_pct / 60.0)) * 15.0
    lat_penalty = min(1.0, max(0.0, (p95_latency_ms - 150.0) / 1350.0))
    lat_component = (1.0 - lat_penalty) * 10.0

    score = int(round(max(0.0, min(100.0, avail_component + mttr_component + err_component + lat_component))))
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 65:
        grade = "C"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"

    return ExperimentMetrics(
        total_requests=total,
        failed_requests=failed,
        availability_pct=availability_pct,
        error_rate_pct=error_rate_pct,
        mttr_s=mttr_s,
        p95_latency_ms=p95_latency_ms,
        avg_latency_ms=avg_latency_ms,
        resilience_score=score,
        grade=grade,
    )
