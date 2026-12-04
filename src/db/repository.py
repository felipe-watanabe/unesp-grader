"""SQLite persistence: storage paths and the repository connection lifecycle."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
import platformdirs

# The single writer for the process: every write method acquires this lock so
# concurrent tasks never interleave a multi-statement write.
_WRITE_LOCK = asyncio.Lock()


def get_data_dir() -> Path:
    """Return the per-user data directory that holds the database and uploads."""
    return Path(platformdirs.user_data_dir("unesp-grader"))


def get_db_path() -> Path:
    """Return the path of the SQLite database file."""
    return get_data_dir() / "unesp_grader.db"


def get_uploads_dir() -> Path:
    """Return the directory that stores uploaded document files."""
    return get_data_dir() / "uploads"


class Repository:
    """Owns one ``aiosqlite`` connection to the persistence database."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else get_db_path()
        self._conn: aiosqlite.Connection | None = None
        self._write_lock = _WRITE_LOCK

    async def connect(self) -> None:
        """Open the database, enable WAL/foreign keys, and restrict permissions."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(self.path)
        try:
            await conn.execute("PRAGMA journal_mode=WAL")
            await conn.execute("PRAGMA foreign_keys=ON")
            await conn.commit()
            self._conn = conn
        except BaseException:
            await conn.close()
            raise
        if os.name == "posix":
            os.chmod(self.path.parent, 0o700)
            os.chmod(self.path, 0o600)

    async def close(self) -> None:
        """Close the database connection, if one is open."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def check_database_ready(self) -> bool:
        """Return ``True`` when the connection answers ``SELECT 1``."""
        if self._conn is None:
            return False
        try:
            async with self._conn.execute("SELECT 1") as cursor:
                await cursor.fetchone()
        except Exception:
            return False
        return True


@asynccontextmanager
async def open_repository(path: Path | None = None) -> AsyncIterator[Repository]:
    """Yield a connected repository and close it on exit."""
    repository = Repository(path)
    await repository.connect()
    try:
        yield repository
    finally:
        await repository.close()
