"""Log-file resolution and rotating handler setup for the UNESP grader.

The CLI is the single writer of the on-disk log: it configures a rotating
handler here and pipes the FastAPI/Streamlit subprocess output through it.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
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


_CREDENTIAL_RE = re.compile(
    r"(?i)\b(authorization|api[-_]?key|x-api-key|cf-aig-authorization)(\s*[:=]\s*)\S+"
)
_BEARER_RE = re.compile(r"(?i)\b(bearer\s+)\S+")


def redact_text(text: str, secrets: Iterable[str] = ()) -> str:
    """Mask credential values in ``text``, returning the redacted string."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<redacted>")
    text = _CREDENTIAL_RE.sub(r"\1\2<redacted>", text)
    text = _BEARER_RE.sub(r"\1<redacted>", text)
    return text


class SecretRedactionFilter(logging.Filter):
    """Drop raw credentials from log records before they reach a handler."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(secret for secret in secrets if secret)

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the record's message with credential values redacted."""
        record.msg = redact_text(record.getMessage(), self._secrets)
        record.args = ()
        return True
