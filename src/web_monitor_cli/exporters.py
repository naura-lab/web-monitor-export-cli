"""Structured CSV, JSON, and self-contained dark-themed HTML report exporters."""

from __future__ import annotations

from dataclasses import asdict
import csv
import html
import json
from pathlib import Path

from .models import MonitorSummary

CSV_COLUMNS: tuple[str, ...] = (
    "name",
    "url",
    "method",
    "state",
    "status_code",
    "expected_status",
    "latency_ms",
    "attempts",
    "keyword_matched",
    "final_url",
    "content_length",
    "error",
    "checked_at_utc",
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula-injection prefixes on untrusted string cells."""
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return str(value)
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def export_csv(summary: MonitorSummary, output_path: Path) -> Path:
    """Write deterministic RFC-4180 CSV report with formula-safe string cells."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for row in summary.results:
            writer.writerow(
                [
                    sanitize_csv_cell(row.name),
                    sanitize_csv_cell(row.url),
                    sanitize_csv_cell(row.method),
                    sanitize_csv_cell(row.state),
                    "" if row.status_code is None else row.status_code,
                    row.expected_status,
                    f"{row.latency_ms:.2f}",
                    row.attempts,
                    "" if row.keyword_matched is None else str(row.keyword_matched).lower(),
                    sanitize_csv_cell(row.final_url),
                    row.content_length,
                    sanitize_csv_cell(row.error),
                    sanitize_csv_cell(row.checked_at_utc),
                ]
            )
    return output_path


def export_json(summary: MonitorSummary, output_path: Path) -> Path:
    """Write structured JSON telemetry report."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(summary)
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path


def render_html_report(summary: MonitorSummary, title: str = "Endpoint Health Report") -> str:
    """Render a self-contained dark-aesthetic HTML report with zero external requests."""
    max_latency = max((r.latency_ms for r in summary.results), default=1.0) or 1.0
    rows_html: list[str] = []

    for r in summary.results:
        bar_pct = min(100.0, max(3.0, (r.latency_ms / max_latency) * 100.0))
        status_display = str(r.status_code) if r.status_code is not None else "—"
        kw_display = (
            "—"
            if r.keyword_matched is None
            else ("pass" if r.keyword_matched else "fail")
        )
        err_display = html.escape(r.error) if r.error else "—"
        rows_html.append(
            f"""        <tr>
          <td class="primary">{html.escape(r.name)}</td>
          <td class="mono"><a href="{html.escape(r.url, quote=True)}" rel="noreferrer">{html.escape(r.url)}</a></td>
          <td><span class="pill pill-{html.escape(r.state)}">{html.escape(r.state.upper())}</span></td>
          <td class="mono">{html.escape(status_display)} <span class="muted">/ {r.expected_status}</span></td>
          <td class="mono">
            <div class="lat-wrap">
              <span>{r.latency_ms:.2f} ms</span>
              <div class="lat-track"><div class="lat-fill fill-{html.escape(r.state)}" style="width:{bar_pct:.1f}%"></div></div>
            </div>
          </td>
          <td class="mono">{r.attempts}</td>
          <td class="mono">{kw_display}</td>
          <td class="mono error-col">{err_display}</td>
        </tr>"""
        )

    tbody = "\n".join(rows_html)
    escaped_title = html.escape(title)
    escaped_ts = html.escape(summary.generated_at_utc)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escaped_title}</title>
  <style>
    :root {{
      --bg: #0b0f17;
      --panel: #111827;
      --border: #1f2937;
      --text: #e5e7eb;
      --muted: #9ca3af;
      --healthy: #10b981;
      --healthy-bg: rgba(16, 185, 129, 0.14);
      --degraded: #f59e0b;
      --degraded-bg: rgba(245, 158, 11, 0.14);
      --down: #ef4444;
      --down-bg: rgba(239, 68, 68, 0.14);
      --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 32px 24px;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
    }}
    .container {{ max-width: 1180px; margin: 0 auto; }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      flex-wrap: wrap;
      gap: 12px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 16px;
      margin-bottom: 24px;
    }}
    h1 {{ margin: 0; font-size: 1.35rem; letter-spacing: -0.02em; }}
    .timestamp {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.82rem; color: var(--muted); }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
      gap: 14px;
      margin-bottom: 26px;
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px 16px;
    }}
    .card-label {{ font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }}
    .card-value {{ font-size: 1.5rem; font-weight: 700; margin-top: 4px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .val-healthy {{ color: var(--healthy); }}
    .val-degraded {{ color: var(--degraded); }}
    .val-down {{ color: var(--down); }}
    .val-accent {{ color: var(--accent); }}
    .table-wrap {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow-x: auto;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
    th, td {{ padding: 11px 14px; text-align: left; border-bottom: 1px solid var(--border); vertical-align: middle; }}
    th {{ font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); background: rgba(255, 255, 255, 0.02); }}
    tr:last-child td {{ border-bottom: none; }}
    .primary {{ font-weight: 600; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.82rem; }}
    .muted {{ color: var(--muted); }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .pill {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }}
    .pill-healthy {{ color: var(--healthy); background: var(--healthy-bg); }}
    .pill-degraded {{ color: var(--degraded); background: var(--degraded-bg); }}
    .pill-down {{ color: var(--down); background: var(--down-bg); }}
    .lat-wrap {{ min-width: 115px; }}
    .lat-track {{ height: 4px; background: var(--border); border-radius: 2px; margin-top: 4px; overflow: hidden; }}
    .lat-fill {{ height: 100%; border-radius: 2px; }}
    .fill-healthy {{ background: var(--healthy); }}
    .fill-degraded {{ background: var(--degraded); }}
    .fill-down {{ background: var(--down); }}
    .error-col {{ color: var(--muted); max-width: 260px; word-break: break-word; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>{escaped_title}</h1>
      <div class="timestamp">generated_utc: {escaped_ts}</div>
    </header>

    <section class="grid">
      <div class="card"><div class="card-label">Total Endpoints</div><div class="card-value">{summary.total}</div></div>
      <div class="card"><div class="card-label">Healthy</div><div class="card-value val-healthy">{summary.healthy}</div></div>
      <div class="card"><div class="card-label">Degraded</div><div class="card-value val-degraded">{summary.degraded}</div></div>
      <div class="card"><div class="card-label">Down</div><div class="card-value val-down">{summary.down}</div></div>
      <div class="card"><div class="card-label">P50 Latency</div><div class="card-value val-accent">{summary.p50_latency_ms:.2f} ms</div></div>
      <div class="card"><div class="card-label">P95 Latency</div><div class="card-value val-accent">{summary.p95_latency_ms:.2f} ms</div></div>
    </section>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Target</th>
            <th>URL</th>
            <th>State</th>
            <th>Status</th>
            <th>Latency</th>
            <th>Attempts</th>
            <th>Keyword</th>
            <th>Diagnostic</th>
          </tr>
        </thead>
        <tbody>
{tbody}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""


def export_html(
    summary: MonitorSummary,
    output_path: Path,
    *,
    title: str = "Endpoint Health Report",
) -> Path:
    """Write dark-themed self-contained HTML report to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_html_report(summary, title=title), encoding="utf-8")
    return output_path
