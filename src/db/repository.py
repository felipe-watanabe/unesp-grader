"""SQLite persistence: storage paths and the repository connection lifecycle."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import platformdirs

from src.pipeline.transcriber import Transcription

# The single writer for the process: every write method acquires this lock so
# concurrent tasks never interleave a multi-statement write.
_WRITE_LOCK = asyncio.Lock()

SCHEMA_VERSION = 1

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS transcription_cache (
    cache_key TEXT PRIMARY KEY,
    transcription_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('response', 'statement', 'answer_key')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    storage_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    original_filename TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    response_document_id INTEGER REFERENCES documents(id),
    statement_document_id INTEGER REFERENCES documents(id),
    answer_key_document_id INTEGER REFERENCES documents(id),
    response_transcription_json TEXT NOT NULL,
    statement_transcription_json TEXT,
    answer_key_transcription_json TEXT
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    label TEXT NOT NULL,
    text TEXT NOT NULL,
    response_section TEXT NOT NULL,
    answer_key_section TEXT
);

CREATE TABLE IF NOT EXISTS question_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    key_source TEXT NOT NULL,
    derived_answer TEXT,
    score REAL NOT NULL,
    max_score REAL NOT NULL,
    steps_json TEXT NOT NULL,
    feedback TEXT NOT NULL
);
"""


class SchemaVersionError(RuntimeError):
    """Raised when the stored schema is newer than this application supports."""


async def _create_schema(conn: aiosqlite.Connection) -> None:
    """Create the six persistence tables when they do not exist yet."""
    await conn.executescript(_SCHEMA_SQL)
    await conn.commit()


async def _read_user_version(conn: aiosqlite.Connection) -> int:
    """Return the schema version stored in SQLite's ``user_version`` pragma."""
    async with conn.execute("PRAGMA user_version") as cursor:
        row = await cursor.fetchone()
    return int(row[0]) if row is not None else 0


async def _migrate(conn: aiosqlite.Connection) -> None:
    """Bring the schema up to ``SCHEMA_VERSION`` without destroying data."""
    version = await _read_user_version(conn)
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"O banco de dados usa a versão de esquema {version}, mas esta versão do "
            f"aplicativo suporta no máximo {SCHEMA_VERSION}. Atualize o aplicativo."
        )
    if version == 0:
        await _create_schema(conn)
    elif version < SCHEMA_VERSION:
        # Incremental migrations are chained here as the schema evolves.
        pass
    if version != SCHEMA_VERSION:
        await conn.execute(f"PRAGMA user_version = {int(SCHEMA_VERSION)}")
        await conn.commit()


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
            await _migrate(conn)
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

    def _connection(self) -> aiosqlite.Connection:
        """Return the open connection, or fail when ``connect()`` was not called."""
        if self._conn is None:
            raise RuntimeError("Repository não está conectado; chame connect() antes de usá-lo.")
        return self._conn

    async def get_cached_transcription(self, cache_key: str) -> Transcription | None:
        """Return the cached transcription for ``cache_key``, or ``None`` on a miss."""
        conn = self._connection()
        async with conn.execute(
            "SELECT transcription_json FROM transcription_cache WHERE cache_key = ?",
            (cache_key,),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        return Transcription.model_validate_json(str(row[0]))

    async def put_cached_transcription(self, cache_key: str, transcription: Transcription) -> None:
        """Store the transcription for ``cache_key``, replacing any previous entry."""
        conn = self._connection()
        payload = transcription.model_dump_json()
        created_at = datetime.now(UTC).isoformat()
        async with self._write_lock:
            await conn.execute(
                """
                INSERT INTO transcription_cache (cache_key, transcription_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    transcription_json = excluded.transcription_json,
                    created_at = excluded.created_at
                """,
                (cache_key, payload, created_at),
            )
            await conn.commit()


@asynccontextmanager
async def open_repository(path: Path | None = None) -> AsyncIterator[Repository]:
    """Yield a connected repository and close it on exit."""
    repository = Repository(path)
    await repository.connect()
    try:
        yield repository
    finally:
        await repository.close()
