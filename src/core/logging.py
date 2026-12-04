"""Log-file resolution and rotating handler setup for the UNESP grader.

The CLI is the single writer of the on-disk log: it configures a rotating
handler here and pipes the FastAPI/Streamlit subprocess output through it.
"""

from __future__ import annotations

import logging
from pathlib import Path

import platformdirs

LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "unesp-grader.log"
MAX_LOG_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 5


def get_log_dir() -> Path:
    """Return the directory that holds the application log files."""
    return Path(platformdirs.user_data_dir("unesp-grader")) / LOG_DIR_NAME


def get_log_path() -> Path:
    """Return the path of the active application log file."""
    return get_log_dir() / LOG_FILE_NAME


def resolve_log_level(raw: str) -> int:
    """Map a level name to its ``logging`` constant, defaulting to ``INFO``.

    Valid names are ``DEBUG``, ``INFO``, ``WARNING``, and ``ERROR``
    (case-insensitive); anything unrecognized resolves to ``INFO``.
    """
    level = logging.getLevelNamesMapping().get(raw.strip().upper())
    return level if isinstance(level, int) else logging.INFO
