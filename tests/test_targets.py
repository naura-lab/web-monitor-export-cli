"""Offline tests for URL validation and JSON/text target loading."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from web_monitor_cli.targets import TargetValidationError, load_targets, validate_http_url


def test_validate_http_url_accepts_http_and_https() -> None:
    assert validate_http_url(" https://example.com/health ") == "https://example.com/health"
    assert validate_http_url("http://localhost:8080/live") == "http://localhost:8080/live"


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://example.com/resource",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://",
        "example.com/no-scheme",
    ],
)
def test_validate_http_url_rejects_unsafe_or_malformed_urls(bad_url: str) -> None:
    with pytest.raises(TargetValidationError):
        validate_http_url(bad_url)


def test_load_targets_from_json_and_text_files(tmp_path: Path) -> None:
    json_file = tmp_path / "targets.json"
    json_file.write_text(
        json.dumps(
            [
                {
                    "name": "API Gateway",
                    "url": "https://api.example.test/v1/ping",
                    "expected_status": 204,
                    "method": "HEAD",
                },
                "https://status.example.test",
            ]
        ),
        encoding="utf-8",
    )

    loaded_json = load_targets(targets_file=json_file, expected_status=200)
    assert len(loaded_json) == 2
    assert loaded_json[0].name == "API Gateway"
    assert loaded_json[0].expected_status == 204
    assert loaded_json[0].method == "HEAD"
    assert loaded_json[1].url == "https://status.example.test"
    assert loaded_json[1].expected_status == 200

    txt_file = tmp_path / "targets.txt"
    txt_file.write_text(
        "# Comment header\n\nhttps://one.example.test\nhttps://two.example.test\n",
        encoding="utf-8",
    )
    loaded_txt = load_targets(
        cli_urls=["https://zero.example.test"],
        targets_file=txt_file,
        keyword="ok",
    )
    assert [t.url for t in loaded_txt] == [
        "https://zero.example.test",
        "https://one.example.test",
        "https://two.example.test",
    ]
    assert all(t.keyword == "ok" for t in loaded_txt)


def test_load_targets_requires_at_least_one_target() -> None:
    with pytest.raises(TargetValidationError, match="No targets specified"):
        load_targets()
