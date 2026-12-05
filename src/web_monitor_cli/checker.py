"""Async concurrent HTTP/HTTPS endpoint checker with bounded retries."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Sequence

import httpx

from .models import MonitorSummary, ProbeResult, TargetSpec, summarize_results


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


async def _probe_single(
    client: httpx.AsyncClient,
    spec: TargetSpec,
    *,
    semaphore: asyncio.Semaphore,
    retries: int,
    retry_delay_seconds: float,
) -> ProbeResult:
    max_attempts = max(1, retries + 1)
    last_error = ""
    last_status: int | None = None
    last_latency = 0.0
    final_url = spec.url
    content_length = 0

    async with semaphore:
        for attempt in range(1, max_attempts + 1):
            started = time.perf_counter()
            try:
                response = await client.request(spec.method, spec.url)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                last_latency = elapsed_ms
                last_status = response.status_code
                final_url = str(response.url)
                body_bytes = response.content
                content_length = len(body_bytes)

                status_ok = response.status_code == spec.expected_status
                if not status_ok and response.status_code >= 500 and attempt < max_attempts:
                    last_error = f"http_{response.status_code}"
                    if retry_delay_seconds > 0:
                        await asyncio.sleep(retry_delay_seconds)
                    continue

                keyword_matched: bool | None = None
                if spec.keyword is not None:
                    decoded = body_bytes.decode("utf-8", errors="replace")
                    keyword_matched = spec.keyword in decoded

                if not status_ok:
                    state = "down" if response.status_code >= 500 else "degraded"
                    err = f"expected_status={spec.expected_status},got={response.status_code}"
                    return ProbeResult(
                        name=spec.label,
                        url=spec.url,
                        method=spec.method,
                        state=state,
                        status_code=response.status_code,
                        expected_status=spec.expected_status,
                        latency_ms=elapsed_ms,
                        attempts=attempt,
                        keyword_matched=keyword_matched,
                        final_url=final_url,
                        content_length=content_length,
                        error=err,
                        checked_at_utc=_utc_now_iso(),
                    )

                if keyword_matched is False:
                    return ProbeResult(
                        name=spec.label,
                        url=spec.url,
                        method=spec.method,
                        state="degraded",
                        status_code=response.status_code,
                        expected_status=spec.expected_status,
                        latency_ms=elapsed_ms,
                        attempts=attempt,
                        keyword_matched=False,
                        final_url=final_url,
                        content_length=content_length,
                        error=f"missing_keyword:{spec.keyword}",
                        checked_at_utc=_utc_now_iso(),
                    )

                return ProbeResult(
                    name=spec.label,
                    url=spec.url,
                    method=spec.method,
                    state="healthy",
                    status_code=response.status_code,
                    expected_status=spec.expected_status,
                    latency_ms=elapsed_ms,
                    attempts=attempt,
                    keyword_matched=keyword_matched,
                    final_url=final_url,
                    content_length=content_length,
                    error="",
                    checked_at_utc=_utc_now_iso(),
                )

            except httpx.TimeoutException:
                last_latency = round((time.perf_counter() - started) * 1000.0, 2)
                last_error = "timeout"
            except httpx.HTTPError as exc:
                last_latency = round((time.perf_counter() - started) * 1000.0, 2)
                last_error = f"transport_error:{type(exc).__name__}"

            if attempt < max_attempts and retry_delay_seconds > 0:
                await asyncio.sleep(retry_delay_seconds)

    return ProbeResult(
        name=spec.label,
        url=spec.url,
        method=spec.method,
        state="down",
        status_code=last_status,
        expected_status=spec.expected_status,
        latency_ms=last_latency,
        attempts=max_attempts,
        keyword_matched=False if spec.keyword is not None else None,
        final_url=final_url,
        content_length=content_length,
        error=last_error or "unreachable",
        checked_at_utc=_utc_now_iso(),
    )


async def run_monitor(
    targets: Sequence[TargetSpec],
    *,
    concurrency: int = 10,
    timeout_seconds: float = 10.0,
    retries: int = 1,
    retry_delay_seconds: float = 0.2,
    follow_redirects: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MonitorSummary:
    """Probe all targets concurrently and return an aggregated MonitorSummary."""
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be > 0")
    if retries < 0:
        raise ValueError("retries must be >= 0")

    semaphore = asyncio.Semaphore(concurrency)
    headers = {"User-Agent": "web-monitor-export-cli/0.1"}

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=follow_redirects,
        headers=headers,
        transport=transport,
    ) as client:
        tasks = [
            _probe_single(
                client,
                spec,
                semaphore=semaphore,
                retries=retries,
                retry_delay_seconds=retry_delay_seconds,
            )
            for spec in targets
        ]
        results = await asyncio.gather(*tasks)

    return summarize_results(results, generated_at_utc=_utc_now_iso())
