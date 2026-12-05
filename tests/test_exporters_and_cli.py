"""Offline tests for CSV formula guard, dark HTML report escaping, and CLI exit codes."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import httpx

from web_monitor_cli.cli import main
from web_monitor_cli.exporters import export_csv, export_html, sanitize_csv_cell
from web_monitor_cli.models import ProbeResult, summarize_results


def test_csv_formula_sanitization_and_html_xss_escaping(tmp_path: Path) -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("@SUM(1+1)") == "'@SUM(1+1)"
    assert sanitize_csv_cell("normal-label") == "normal-label"

    sample = ProbeResult(
        name="=Untrusted <script>alert(1)</script>",
        url="https://edge.example.test/check",
        method="GET",
        state="degraded",
        status_code=429,
        expected_status=200,
        latency_ms=42.5,
        attempts=1,
        keyword_matched=False,
        final_url="https://edge.example.test/check",
        content_length=128,
        error="expected_status=200,got=429",
        checked_at_utc="2026-12-05T00:00:00+00:00",
    )
    summary = summarize_results([sample], generated_at_utc="2026-12-05T00:00:00+00:00")

    csv_path = export_csv(summary, tmp_path / "out.csv")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0][0] == "name"
    assert rows[1][0].startswith("'=")

    html_path = export_html(
        summary,
        tmp_path / "out.html",
        title="Nightly <Probe> Dashboard",
    )
    rendered = html_path.read_text(encoding="utf-8")
    assert "--bg: #0b0f17;" in rendered
    assert "Nightly &lt;Probe&gt; Dashboard" in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<script>alert(1)</script>" not in rendered


def test_cli_end_to_end_exports_and_exit_codes(tmp_path: Path) -> None:
    def transport_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "ok.example.test":
            return httpx.Response(200, text="healthy-body")
        return httpx.Response(502, text="bad-gateway")

    transport = httpx.MockTransport(transport_handler)
    csv_out = tmp_path / "report.csv"
    html_out = tmp_path / "report.html"
    json_out = tmp_path / "report.json"

    ok_code = main(
        [
            "--url",
            "https://ok.example.test",
            "--keyword",
            "healthy-body",
            "--csv-out",
            str(csv_out),
            "--html-out",
            str(html_out),
            "--json-out",
            str(json_out),
            "--fail-on-unhealthy",
        ],
        transport=transport,
    )
    assert ok_code == 0
    assert csv_out.is_file()
    assert html_out.is_file()
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["healthy"] == 1
    assert payload["down"] == 0

    fail_code = main(
        [
            "--url",
            "https://ok.example.test",
            "--url",
            "https://broken.example.test",
            "--retries",
            "0",
            "--fail-on-unhealthy",
        ],
        transport=transport,
    )
    assert fail_code == 1

    bad_arg_code = main(["--concurrency", "0", "--url", "https://ok.example.test"])
    assert bad_arg_code == 2
