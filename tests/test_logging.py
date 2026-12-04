"""Unit tests for log path resolution and level mapping."""

from __future__ import annotations

import logging
from pathlib import Path

import platformdirs

from src.core import logging as logging_setup
from src.core.logging import SecretRedactionFilter


def _record(message: str) -> logging.LogRecord:
    return logging.LogRecord("tests", logging.INFO, __file__, 1, message, (), None)


def test_get_log_dir_is_data_dir_logs() -> None:
    """LOG-01: the log directory lives under the app data dir."""
    expected = Path(platformdirs.user_data_dir("unesp-grader")) / "logs"

    assert logging_setup.get_log_dir() == expected


def test_get_log_path_is_dir_filename() -> None:
    """LOG-01: the active log file is named ``unesp-grader.log`` in that dir."""
    assert logging_setup.get_log_path() == logging_setup.get_log_dir() / "unesp-grader.log"


def test_log_constants_match_spec() -> None:
    """LOG-01: rotation is 5 MB with 5 backups."""
    assert logging_setup.MAX_LOG_BYTES == 5 * 1024 * 1024
    assert logging_setup.BACKUP_COUNT == 5


def test_resolve_log_level_maps_valid_names() -> None:
    """LOG-09: recognized level names map to their logging constants."""
    assert logging_setup.resolve_log_level("debug") == logging.DEBUG
    assert logging_setup.resolve_log_level("INFO") == logging.INFO
    assert logging_setup.resolve_log_level("Warning") == logging.WARNING
    assert logging_setup.resolve_log_level("ERROR") == logging.ERROR


def test_resolve_log_level_falls_back_to_info_on_invalid() -> None:
    """LOG-09: unrecognized or empty input falls back to INFO."""
    assert logging_setup.resolve_log_level("garbage") == logging.INFO
    assert logging_setup.resolve_log_level("") == logging.INFO


def test_filter_masks_configured_secret() -> None:
    """LOG-03: a configured secret value is replaced with ``<redacted>``."""
    record = _record("api key is sk-secret-123 here")

    assert SecretRedactionFilter(["sk-secret-123"]).filter(record) is True
    assert record.getMessage() == "api key is <redacted> here"


def test_filter_masks_authorization_header() -> None:
    """LOG-03: an ``authorization`` header value is redacted."""
    record = _record("Authorization: Bearer token-xyz")

    SecretRedactionFilter().filter(record)

    assert "token-xyz" not in record.getMessage()
    assert "Authorization" in record.getMessage()


def test_filter_masks_api_key_headers() -> None:
    """LOG-03: ``x-api-key`` and ``cf-aig-authorization`` values are redacted."""
    record = _record("x-api-key: abc123 and cf-aig-authorization: def456")

    SecretRedactionFilter().filter(record)

    assert "abc123" not in record.getMessage()
    assert "def456" not in record.getMessage()


def test_filter_masks_bearer_token() -> None:
    """LOG-03: a standalone ``Bearer`` token is redacted."""
    record = _record("Bearer secret-token-99")

    SecretRedactionFilter().filter(record)

    assert "secret-token-99" not in record.getMessage()


def test_filter_leaves_non_secret_text_unchanged() -> None:
    """LOG-03: ordinary text is untouched."""
    record = _record("question 1 scored 0.5 of 1.0")

    SecretRedactionFilter().filter(record)

    assert record.getMessage() == "question 1 scored 0.5 of 1.0"
