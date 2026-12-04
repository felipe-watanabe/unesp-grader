"""Unit tests for log path resolution and level mapping."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import platformdirs
import pytest

from src.core import logging as logging_setup
from src.core.logging import SecretRedactionFilter


def _record(message: str) -> logging.LogRecord:
    return logging.LogRecord("tests", logging.INFO, __file__, 1, message, (), None)


@pytest.fixture(autouse=True)
def _isolate_root_logger() -> Iterator[None]:
    """Remove handlers installed by ``configure_logging`` after each test."""
    root = logging.getLogger()
    original_level = root.level
    yield
    for handler in list(root.handlers):
        if isinstance(
            handler,
            (logging_setup._AppFileHandler, logging_setup._AppStderrHandler),
        ):
            root.removeHandler(handler)
            handler.close()
    root.setLevel(original_level)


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


def test_configure_creates_log_file_and_returns_path(tmp_path: Path) -> None:
    """LOG-01/LOG-07: the log dir and file are created and the path is returned."""
    path = logging_setup.configure_logging(tmp_path / "logs" / "app.log")

    assert path == tmp_path / "logs" / "app.log"
    assert path is not None and path.exists()


def test_configure_writes_records_to_file(tmp_path: Path) -> None:
    """LOG-01: INFO records are written to the log file."""
    logging_setup.configure_logging(tmp_path / "logs" / "app.log")

    logging.info("hello-log")

    content = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    assert "hello-log" in content


def test_configure_honors_level(tmp_path: Path) -> None:
    """LOG-09: DEBUG is captured at DEBUG and excluded at the default INFO."""
    debug_path = logging_setup.configure_logging(
        tmp_path / "logs" / "debug.log", level=logging.DEBUG
    )
    logging.debug("debug-line")
    assert debug_path is not None and "debug-line" in debug_path.read_text(encoding="utf-8")

    info_path = logging_setup.configure_logging(tmp_path / "logs" / "info.log")
    logging.debug("excluded-line")
    assert info_path is not None
    assert "excluded-line" not in info_path.read_text(encoding="utf-8")


def test_configure_is_idempotent(tmp_path: Path) -> None:
    """LOG-01: re-configuring removes the prior file handler (no duplicates)."""
    logging_setup.configure_logging(tmp_path / "logs" / "first.log")
    logging_setup.configure_logging(tmp_path / "logs" / "second.log")

    root = logging.getLogger()
    file_handlers = [
        h for h in root.handlers if isinstance(h, logging_setup._AppFileHandler)
    ]
    assert len(file_handlers) == 1
    assert file_handlers[0].baseFilename == str(tmp_path / "logs" / "second.log")


def test_configure_rotates_and_prunes_backups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LOG-01/LOG-08: rotation keeps backups and prunes the oldest beyond five."""
    monkeypatch.setattr(logging_setup, "MAX_LOG_BYTES", 100)
    logging_setup.configure_logging(tmp_path / "logs" / "app.log")

    for _ in range(10):
        logging.info("x" * 120)

    log_dir = tmp_path / "logs"
    assert (log_dir / "app.log.5").exists()
    assert not (log_dir / "app.log.6").exists()


def test_configure_redacts_configured_secrets(tmp_path: Path) -> None:
    """LOG-03: a secret passed to ``configure_logging`` is masked in the file."""
    logging_setup.configure_logging(tmp_path / "logs" / "app.log", secrets=["sk-12345"])

    logging.info("used key sk-12345")

    content = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    assert "sk-12345" not in content
    assert "<redacted>" in content


def test_configure_falls_back_on_unwritable_dir(tmp_path: Path) -> None:
    """LOG-06: an uncreatable log dir falls back to None without crashing."""
    (tmp_path / "blocked").write_text("not a directory", encoding="utf-8")

    result = logging_setup.configure_logging(tmp_path / "blocked" / "app.log")

    assert result is None


def test_configure_keeps_warnings_on_console(tmp_path: Path) -> None:
    """LOG-05: a stderr handler keeps warnings and errors visible."""
    logging_setup.configure_logging(tmp_path / "logs" / "app.log")

    root = logging.getLogger()
    stderr_handlers = [
        h for h in root.handlers if isinstance(h, logging_setup._AppStderrHandler)
    ]
    assert len(stderr_handlers) == 1
    assert stderr_handlers[0].level == logging.WARNING
