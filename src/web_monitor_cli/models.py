"""Data structures for endpoint probe specifications, results, and batch summaries."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal, Sequence

HealthState = Literal["healthy", "degraded", "down"]


@dataclass(frozen=True)
class TargetSpec:
    """Configuration for a single HTTP/HTTPS endpoint check."""

    url: str
    name: str = ""
    method: str = "GET"
    expected_status: int = 200
    keyword: str | None = None

    @property
    def label(self) -> str:
        return self.name or self.url


@dataclass(frozen=True)
class ProbeResult:
    """Outcome recorded after probing a single TargetSpec."""

    name: str
    url: str
    method: str
    state: HealthState
    status_code: int | None
    expected_status: int
    latency_ms: float
    attempts: int
    keyword_matched: bool | None
    final_url: str
    content_length: int
    error: str
    checked_at_utc: str


@dataclass(frozen=True)
class MonitorSummary:
    """Aggregated telemetry across a full batch run."""

    generated_at_utc: str
    total: int
    healthy: int
    degraded: int
    down: int
    mean_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    results: tuple[ProbeResult, ...]

    @property
    def has_unhealthy(self) -> bool:
        return (self.degraded + self.down) > 0


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    rank = (len(sorted_values) - 1) * q
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(sorted_values[low], 2)
    weight = rank - low
    interpolated = sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight
    return round(interpolated, 2)


def summarize_results(
    results: Sequence[ProbeResult],
    generated_at_utc: str,
) -> MonitorSummary:
    """Compute state counts and latency percentiles from probe results."""
    ordered = tuple(results)
    healthy = sum(1 for r in ordered if r.state == "healthy")
    degraded = sum(1 for r in ordered if r.state == "degraded")
    down = sum(1 for r in ordered if r.state == "down")

    latencies = sorted(r.latency_ms for r in ordered if r.latency_ms >= 0)
    mean_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    return MonitorSummary(
        generated_at_utc=generated_at_utc,
        total=len(ordered),
        healthy=healthy,
        degraded=degraded,
        down=down,
        mean_latency_ms=mean_ms,
        p50_latency_ms=_percentile(latencies, 0.50),
        p95_latency_ms=_percentile(latencies, 0.95),
        results=ordered,
    )
