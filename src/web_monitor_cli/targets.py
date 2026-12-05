"""Target specification parsing and strict HTTP/HTTPS URL validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

from .models import TargetSpec


class TargetValidationError(ValueError):
    """Raised when an input URL or targets file is malformed."""


def validate_http_url(url: str) -> str:
    """Ensure URL has an explicit http/https scheme and network host."""
    candidate = url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise TargetValidationError(
            f"Unsupported URL scheme in {candidate!r}; expected http or https."
        )
    if not parsed.netloc:
        raise TargetValidationError(f"Missing hostname in URL: {candidate!r}")
    return candidate


def _spec_from_dict(
    raw: dict[str, object],
    *,
    default_expected_status: int = 200,
    default_keyword: str | None = None,
) -> TargetSpec:
    raw_url = raw.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise TargetValidationError("Target entry is missing a non-empty 'url' field.")
    url = validate_http_url(raw_url)
    name = str(raw.get("name", "")).strip()
    method = str(raw.get("method", "GET")).strip().upper() or "GET"
    if method not in {"GET", "HEAD"}:
        raise TargetValidationError(f"Unsupported HTTP method {method!r}; use GET or HEAD.")

    raw_status = raw.get("expected_status", default_expected_status)
    if not isinstance(raw_status, int) or isinstance(raw_status, bool) or not (100 <= raw_status <= 599):
        raise TargetValidationError(f"Invalid expected_status: {raw_status!r}")

    raw_kw = raw.get("keyword", default_keyword)
    keyword = str(raw_kw) if raw_kw is not None and str(raw_kw) != "" else None
    return TargetSpec(
        url=url,
        name=name,
        method=method,
        expected_status=raw_status,
        keyword=keyword,
    )


def load_targets(
    *,
    cli_urls: Iterable[str] = (),
    targets_file: Path | None = None,
    expected_status: int = 200,
    keyword: str | None = None,
) -> list[TargetSpec]:
    """Combine CLI --url flags and JSON/line-delimited target files."""
    if not (100 <= expected_status <= 599):
        raise TargetValidationError(
            f"expected_status must be between 100 and 599, got {expected_status}"
        )

    specs: list[TargetSpec] = []
    for item in cli_urls:
        validated = validate_http_url(item)
        specs.append(
            TargetSpec(
                url=validated,
                expected_status=expected_status,
                keyword=keyword,
            )
        )

    if targets_file is not None:
        if not targets_file.is_file():
            raise TargetValidationError(f"Targets file not found: {targets_file}")
        content = targets_file.read_text(encoding="utf-8").strip()
        if not content:
            raise TargetValidationError(f"Targets file is empty: {targets_file}")

        if targets_file.suffix.lower() == ".json" or content.startswith("["):
            try:
                parsed_json = json.loads(content)
            except json.JSONDecodeError as exc:
                raise TargetValidationError(
                    f"Malformed JSON in {targets_file}: {exc}"
                ) from exc
            if not isinstance(parsed_json, list):
                raise TargetValidationError("JSON targets file must contain a top-level array.")
            for entry in parsed_json:
                if isinstance(entry, str):
                    specs.append(
                        TargetSpec(
                            url=validate_http_url(entry),
                            expected_status=expected_status,
                            keyword=keyword,
                        )
                    )
                elif isinstance(entry, dict):
                    specs.append(
                        _spec_from_dict(
                            entry,
                            default_expected_status=expected_status,
                            default_keyword=keyword,
                        )
                    )
                else:
                    raise TargetValidationError(
                        f"Unsupported target entry type: {type(entry).__name__}"
                    )
        else:
            for line in content.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                specs.append(
                    TargetSpec(
                        url=validate_http_url(stripped),
                        expected_status=expected_status,
                        keyword=keyword,
                    )
                )

    if not specs:
        raise TargetValidationError(
            "No targets specified. Pass one or more --url flags or --targets-file."
        )
    return specs
