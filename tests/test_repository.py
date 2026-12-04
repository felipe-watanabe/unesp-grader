"""Integration tests for the SQLite repository connection lifecycle (PERS-01)."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import aiosqlite
import pytest

from src.db.repository import (
    Repository,
    get_data_dir,
    get_db_path,
    get_uploads_dir,
    open_repository,
)

pytestmark = pytest.mark.integration


def test_get_db_path_composes_under_data_dir() -> None:
    """PERS-01: the DB and uploads paths live under the platform data directory."""
    assert get_db_path() == get_data_dir() / "unesp_grader.db"
    assert get_uploads_dir() == get_data_dir() / "uploads"


async def test_connect_creates_parent_directory_and_db_file(tmp_path: Path) -> None:
    """PERS-01: connecting creates the missing parent directory and DB file."""
    db_path = tmp_path / "sub" / "db.sqlite"

    await Repository(db_path).connect()

    assert db_path.parent.is_dir()
    assert db_path.is_file()


async def test_connect_sets_wal_journal_mode(tmp_path: Path) -> None:
    """PERS-01: the database runs in WAL journal mode after connecting."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path):
        pass

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute("PRAGMA journal_mode") as cursor:
            row = await cursor.fetchone()

    assert row is not None
    assert str(row[0]).lower() == "wal"


async def test_check_database_ready_true_on_connected_db(tmp_path: Path) -> None:
    """PERS-01: the readiness probe succeeds against a connected database."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        assert await repository.check_database_ready() is True


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits do not exist on Windows")
async def test_connect_restricts_permissions_on_posix(tmp_path: Path) -> None:
    """PERS-01: the data dir is 0700 and the DB file is 0600 on POSIX."""
    db_path = tmp_path / "sub" / "db.sqlite"

    await Repository(db_path).connect()

    assert stat.S_IMODE(db_path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(db_path.stat().st_mode) == 0o600
