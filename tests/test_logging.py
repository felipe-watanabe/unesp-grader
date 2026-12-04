"""Unit tests for log path resolution and level mapping."""

from __future__ import annotations

import logging
from pathlib import Path

import platformdirs

from src.core import logging as logging_setup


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
