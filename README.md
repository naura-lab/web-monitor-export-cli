# web-monitor-export-cli

Async Python public-endpoint HTTP/HTTPS probe CLI built on **`httpx`** and **`asyncio`**. Executes semaphore-bounded concurrent checks with configurable retries, status/keyword assertions, latency percentile aggregation (`p50`/`p95`), formula-safe **CSV** export, and self-contained **dark-themed HTML** reports.

---

## Pipeline Architecture

```mermaid
flowchart LR
    CLI["CLI Flags & Targets File"] --> VAL["Target Validator (HTTP/HTTPS)"]
    VAL --> SEM["Asyncio Semaphore Pool"]
    SEM --> HTTP["httpx.AsyncClient (Timeout + Retries)"]
    HTTP --> AGG["Telemetry Aggregator (State & P50/P95)"]
    AGG --> CON["Console Summary + Exit Code"]
    AGG --> CSV["RFC-4180 CSV Exporter (Formula-Safe)"]
    AGG --> HTML["Dark-Themed Self-Contained HTML Report"]
    AGG --> JSON["Structured JSON Telemetry"]
```

### Engineering Highlights

- **Bounded Async Concurrency:** Uses `asyncio.Semaphore` alongside a shared connection-pooled `httpx.AsyncClient` to probe dozens of endpoints without socket exhaustion.
- **Three-State Health Classification:** Distinguishes `healthy` (expected status + optional body keyword match), `degraded` (unexpected 2xx/3xx/4xx status or missing keyword), and `down` (5xx responses, timeouts, or transport errors after retry budget).
- **Safe Structured Exports:**
  - **CSV:** Deterministic columns with spreadsheet formula-injection neutralization (`=`, `+`, `-`, `@` prefixes escaped).
  - **HTML:** Zero-dependency dark UI (`#0b0f17` palette) with summary KPI cards, proportional latency bars, and strict `html.escape` XSS sanitization.
  - **CI/Automation Ready:** `--fail-on-unhealthy` returns exit code `1` whenever degraded or down targets are detected.

---

## Project Layout

```text
web-monitor-export-cli/
├── examples/
│   └── targets.example.json
├── LICENSE
├── pyproject.toml
├── src/
│   └── web_monitor_cli/
│       ├── checker.py      # Concurrent httpx probe engine & retry loop
│       ├── cli.py          # CLI argument parser, console summary & exit codes
│       ├── exporters.py    # CSV, dark HTML template & JSON report writers
│       ├── models.py       # TargetSpec, ProbeResult & percentile math
│       └── targets.py      # URL scheme validator & JSON/text file loader
└── tests/
    ├── test_checker.py
    ├── test_exporters_and_cli.py
    └── test_targets.py
```

---

## Quickstart

### 1. Install

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux / macOS:      source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Run Ad-Hoc Endpoint Checks

```bash
web-monitor \
  --url https://example.com \
  --url https://example.org \
  --keyword "Example Domain" \
  --csv-out reports/latest.csv \
  --html-out reports/latest.html
```

### 3. Run From a Structured Targets File

```bash
web-monitor \
  --targets-file examples/targets.example.json \
  --concurrency 8 \
  --timeout 5.0 \
  --retries 2 \
  --html-out reports/status.html \
  --json-out reports/status.json \
  --fail-on-unhealthy
```

---

## CLI Reference

| Flag | Default | Description |
| :--- | :--- | :--- |
| `-u`, `--url` | *(repeatable)* | Target `http://` or `https://` endpoint URL |
| `-f`, `--targets-file` | `None` | Path to JSON target array or newline-delimited URL list |
| `-c`, `--concurrency` | `10` | Maximum concurrent in-flight HTTP requests |
| `-t`, `--timeout` | `10.0` | Per-request timeout in seconds |
| `-r`, `--retries` | `1` | Retry count on network timeout or `5xx` responses |
| `--expected-status` | `200` | Default expected HTTP status code |
| `--keyword` | `None` | Optional substring verified against response body |
| `--csv-out` | `None` | Destination path for CSV report |
| `--html-out` | `None` | Destination path for dark-themed HTML report |
| `--json-out` | `None` | Destination path for JSON summary |
| `--title` | `Endpoint Health Report` | Heading rendered in HTML report |
| `--fail-on-unhealthy` | `False` | Exit with status code `1` if any target is `degraded` or `down` |

---

## Offline Test Suite

Every HTTP scenario (200 OK, keyword mismatch, transient 503 recovery, timeout exhaustion, CSV formula sanitization, and XSS-safe HTML rendering) is tested 100% offline via `httpx.MockTransport`:

```bash
pytest
```

---

## License

MIT — see [LICENSE](./LICENSE).
