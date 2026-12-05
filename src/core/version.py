"""Runtime version identifier derived from git, with a package-version fallback."""

from __future__ import annotations

import subprocess
from functools import lru_cache
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

_PACKAGE_NAME = "unesp-grader"
_REPO_ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def get_version() -> str:
    """Return a short git revision (``--dirty`` when uncommitted) or the package version.

    While running from the repository via ``uv``, the git identifier (e.g. ``6bdc888``
    or ``6bdc888-dirty``) pins the exact commit for diagnostics. When git is
    unavailable — an installed or frozen distribution — fall back to the package
    version reported by ``importlib.metadata`` (e.g. ``0.1.0``), then ``"unknown"``.
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(_REPO_ROOT), "describe", "--always", "--dirty"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        result = None
    if result is not None and result.returncode == 0:
        revision = result.stdout.strip()
        if revision:
            return revision

    try:
        return package_version(_PACKAGE_NAME)
    except PackageNotFoundError:
        return "unknown"
