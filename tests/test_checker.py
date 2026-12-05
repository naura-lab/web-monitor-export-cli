"""Offline async tests for concurrent endpoint checking and retry behavior."""

from __future__ import annotations

import asyncio
import httpx

from web_monitor_cli.checker import run_monitor
from web_monitor_cli.models import TargetSpec


def test_run_monitor_classifies_healthy_degraded_and_down_offline() -> None:
    flaky_calls = {"count": 0}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "healthy.example.test":
            return httpx.Response(200, text="service status: READY")
        if host == "recovering.example.test":
            flaky_calls["count"] += 1
            if flaky_calls["count"] == 1:
                return httpx.Response(503, text="temporary overload")
            return httpx.Response(200, text="recovered")
        if host == "wrong-keyword.example.test":
            return httpx.Response(200, text="maintenance mode")
        if host == "not-found.example.test":
            return httpx.Response(404, text="missing")
        if host == "timeout.example.test":
            raise httpx.ReadTimeout("simulated read timeout", request=request)
        return httpx.Response(500, text="fatal")

    targets = [
        TargetSpec(
            name="Primary API",
            url="https://healthy.example.test/health",
            keyword="READY",
        ),
        TargetSpec(
            name="Flaky Worker",
            url="https://recovering.example.test/health",
        ),
        TargetSpec(
            name="Banner Page",
            url="https://wrong-keyword.example.test/",
            keyword="READY",
        ),
        TargetSpec(
            name="Legacy Route",
            url="https://not-found.example.test/old",
        ),
        TargetSpec(
            name="Hanging Upstream",
            url="https://timeout.example.test/slow",
        ),
    ]

    summary = asyncio.run(
        run_monitor(
            targets,
            concurrency=3,
            timeout_seconds=2.0,
            retries=1,
            retry_delay_seconds=0.0,
            transport=httpx.MockTransport(mock_handler),
        )
    )

    assert summary.total == 5
    assert summary.healthy == 2
    assert summary.degraded == 2
    assert summary.down == 1
    assert summary.has_unhealthy is True

    by_name = {r.name: r for r in summary.results}
    assert by_name["Primary API"].state == "healthy"
    assert by_name["Primary API"].keyword_matched is True

    assert by_name["Flaky Worker"].state == "healthy"
    assert by_name["Flaky Worker"].attempts == 2

    assert by_name["Banner Page"].state == "degraded"
    assert by_name["Banner Page"].error == "missing_keyword:READY"

    assert by_name["Legacy Route"].state == "degraded"
    assert by_name["Legacy Route"].status_code == 404

    assert by_name["Hanging Upstream"].state == "down"
    assert by_name["Hanging Upstream"].attempts == 2
    assert by_name["Hanging Upstream"].error == "timeout"
