"""Command-line interface for web-monitor-export-cli."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys
from typing import Sequence

import httpx

from .checker import run_monitor
from .exporters import export_csv, export_html, export_json
from .models import MonitorSummary
from .targets import TargetValidationError, load_targets


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="web-monitor",
        description=(
            "Async public-endpoint HTTP/HTTPS monitor with structured CSV, "
            "dark-themed HTML, and JSON report export."
        ),
    )
    parser.add_argument(
        "-u",
        "--url",
        action="append",
        default=[],
        help="Target HTTP/HTTPS URL to probe (repeatable).",
    )
    parser.add_argument(
        "-f",
        "--targets-file",
        type=Path,
        default=None,
        help="Path to JSON or newline-delimited targets file.",
    )
    parser.add_argument(
        "-c",
        "--concurrency",
        type=int,
        default=10,
        help="Maximum concurrent in-flight requests (default: 10).",
    )
    parser.add_argument(
        "-t",
        "--timeout",
        type=float,
        default=10.0,
        help="Per-request timeout in seconds (default: 10.0).",
    )
    parser.add_argument(
        "-r",
        "--retries",
        type=int,
        default=1,
        help="Retry count on timeout/5xx responses (default: 1).",
    )
    parser.add_argument(
        "--expected-status",
        type=int,
        default=200,
        help="Default expected HTTP status code (default: 200).",
    )
    parser.add_argument(
        "--keyword",
        type=str,
        default=None,
        help="Optional substring expected in response body.",
    )
    parser.add_argument(
        "--csv-out",
        type=Path,
        default=None,
        help="Write structured CSV report to this file path.",
    )
    parser.add_argument(
        "--html-out",
        type=Path,
        default=None,
        help="Write self-contained dark HTML report to this file path.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Write JSON summary telemetry to this file path.",
    )
    parser.add_argument(
        "--title",
        type=str,
        default="Endpoint Health Report",
        help="Custom heading for HTML report.",
    )
    parser.add_argument(
        "--fail-on-unhealthy",
        action="store_true",
        help="Exit with code 1 if any target is degraded or down.",
    )
    return parser


def _print_console_summary(summary: MonitorSummary) -> None:
    print(
        f"Targets: {summary.total} | healthy={summary.healthy} "
        f"degraded={summary.degraded} down={summary.down} | "
        f"p50={summary.p50_latency_ms:.2f}ms p95={summary.p95_latency_ms:.2f}ms"
    )
    for item in summary.results:
        code = item.status_code if item.status_code is not None else "---"
        suffix = f" ({item.error})" if item.error else ""
        print(
            f"  [{item.state.upper():8}] {code}  {item.latency_ms:7.2f}ms  "
            f"{item.name} -> {item.url}{suffix}"
        )


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Execute CLI workflow; returns 0 on success, 1 on unhealthy check, 2 on bad args."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.concurrency < 1:
        print("Error: --concurrency must be >= 1", file=sys.stderr)
        return 2
    if args.timeout <= 0:
        print("Error: --timeout must be > 0", file=sys.stderr)
        return 2
    if args.retries < 0:
        print("Error: --retries must be >= 0", file=sys.stderr)
        return 2

    try:
        targets = load_targets(
            cli_urls=args.url,
            targets_file=args.targets_file,
            expected_status=args.expected_status,
            keyword=args.keyword,
        )
    except TargetValidationError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 2

    summary = asyncio.run(
        run_monitor(
            targets,
            concurrency=args.concurrency,
            timeout_seconds=args.timeout,
            retries=args.retries,
            retry_delay_seconds=0.0 if transport is not None else 0.2,
            transport=transport,
        )
    )

    _print_console_summary(summary)

    if args.csv_out is not None:
        export_csv(summary, args.csv_out)
        print(f"CSV report written: {args.csv_out}")
    if args.html_out is not None:
        export_html(summary, args.html_out, title=args.title)
        print(f"HTML report written: {args.html_out}")
    if args.json_out is not None:
        export_json(summary, args.json_out)
        print(f"JSON report written: {args.json_out}")

    if args.fail_on_unhealthy and summary.has_unhealthy:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
