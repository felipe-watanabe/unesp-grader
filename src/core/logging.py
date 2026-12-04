"""Log-file resolution and rotating handler setup for the UNESP grader.

The CLI is the single writer of the on-disk log: it configures a rotating
handler here and pipes the FastAPI/Streamlit subprocess output through it.
"""

from __future__ import annotations

import logging
import logging.handlers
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
    r"(?i)\b(authorization|api[-_]?key|x-api-key|cf-aig-authorization)(\s*[:=]\s*)\S.*"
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


class _AppFileHandler(logging.handlers.RotatingFileHandler):
    """Marker subclass so ``configure_logging`` can remove its own file handler."""


class _AppStderrHandler(logging.StreamHandler):
    """Marker subclass for the console handler installed by ``configure_logging``."""


logger = logging.getLogger(__name__)


def _remove_app_handlers(root: logging.Logger) -> None:
    """Remove any handlers installed by a prior ``configure_logging`` call."""
    for handler in list(root.handlers):
        if isinstance(handler, (_AppFileHandler, _AppStderrHandler)):
            root.removeHandler(handler)
            handler.close()


def configure_logging(
    log_path: Path | None = None,
    *,
    level: int = logging.INFO,
    secrets: Iterable[str] = (),
) -> Path | None:
    """Install a rotating file handler on the root logger and return its path.

    A stderr handler at ``WARNING`` keeps warnings and errors visible on the
    console. Returns ``None`` when the log directory cannot be created, leaving
    logging to the console only.
    """
    path = log_path or get_log_path()
    root = logging.getLogger()
    _remove_app_handlers(root)

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = _AppFileHandler(
            path,
            maxBytes=MAX_LOG_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
    except OSError:
        logger.warning(
            "Não foi possível criar o arquivo de log em %s; "
            "os logs serão exibidos apenas no terminal.",
            path,
        )
        return None

    redact = SecretRedactionFilter(secrets)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redact)
    root.setLevel(level)
    root.addHandler(file_handler)

    stderr_handler = _AppStderrHandler()
    stderr_handler.setLevel(logging.WARNING)
    stderr_handler.addFilter(redact)
    root.addHandler(stderr_handler)
    return path
