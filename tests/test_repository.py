"""Integration tests for the SQLite repository connection lifecycle (PERS-01)."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import aiosqlite
import pytest

from src.db.repository import (
    SCHEMA_VERSION,
    DocumentRecord,
    FileRecord,
    Repository,
    SchemaVersionError,
    get_data_dir,
    get_db_path,
    get_uploads_dir,
    open_repository,
)
from src.db.storage import StoredFile
from src.pipeline.transcriber import Transcription, TranscriptionLine

pytestmark = pytest.mark.integration


async def _read_user_version(db_path: Path) -> int:
    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute("PRAGMA user_version") as cursor:
            row = await cursor.fetchone()
    assert row is not None
    return int(row[0])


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


async def test_fresh_connect_sets_schema_version(tmp_path: Path) -> None:
    """PERS-08: a fresh database records the current schema version."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path):
        pass

    assert await _read_user_version(db_path) == SCHEMA_VERSION


async def test_fresh_connect_creates_all_six_tables(tmp_path: Path) -> None:
    """PERS-08: a fresh database contains the six persistence tables."""
    db_path = tmp_path / "db.sqlite"
    expected = {
        "transcription_cache",
        "documents",
        "document_files",
        "sessions",
        "questions",
        "question_results",
    }

    async with open_repository(db_path):
        pass

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'") as cursor:
            names = {str(row[0]) for row in await cursor.fetchall()}

    assert expected <= names


async def test_reopening_database_is_idempotent(tmp_path: Path) -> None:
    """PERS-08: reopening an existing database keeps the schema version."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path):
        pass
    async with open_repository(db_path):
        pass

    assert await _read_user_version(db_path) == SCHEMA_VERSION


async def test_newer_schema_version_is_rejected(tmp_path: Path) -> None:
    """PERS-08: a database from a newer app version is refused, not downgraded."""
    db_path = tmp_path / "db.sqlite"
    async with aiosqlite.connect(db_path) as conn:
        await conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        await conn.commit()

    with pytest.raises(SchemaVersionError):
        await Repository(db_path).connect()


def _transcription() -> Transcription:
    return Transcription(
        linhas=[
            TranscriptionLine(numero=1, texto="Primeira linha"),
            TranscriptionLine(numero=2, texto="[RASURA] segunda linha"),
        ],
        total_linhas_validas=2,
        observacoes_visuais=["Figura no canto superior"],
    )


async def test_put_then_get_round_trips_all_fields(tmp_path: Path) -> None:
    """PERS-02/03: a cache hit returns the transcription with every field intact."""
    transcription = _transcription()

    async with open_repository(tmp_path / "db.sqlite") as repository:
        await repository.put_cached_transcription("key:1", transcription)
        cached = await repository.get_cached_transcription("key:1")

    assert cached == transcription
    assert cached is not None
    assert cached.linhas[0].numero == 1
    assert cached.linhas[1].texto == "[RASURA] segunda linha"
    assert cached.total_linhas_validas == 2
    assert cached.observacoes_visuais == ["Figura no canto superior"]


async def test_get_absent_key_returns_none(tmp_path: Path) -> None:
    """PERS-02: a cache miss returns ``None`` without invoking OCR."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        assert await repository.get_cached_transcription("missing") is None


async def test_putting_the_same_key_twice_returns_the_latest(tmp_path: Path) -> None:
    """PERS-02: re-putting a key overwrites the previous transcription."""
    first = _transcription()
    second = Transcription(
        linhas=[TranscriptionLine(numero=1, texto="Resposta revisada")],
        total_linhas_validas=1,
    )

    async with open_repository(tmp_path / "db.sqlite") as repository:
        await repository.put_cached_transcription("key:1", first)
        await repository.put_cached_transcription("key:1", second)
        cached = await repository.get_cached_transcription("key:1")

    assert cached == second
    assert cached != first


async def test_empty_transcription_round_trips(tmp_path: Path) -> None:
    """PERS-02: a transcription with no lines round-trips unchanged."""
    empty = Transcription(linhas=[], total_linhas_validas=0)

    async with open_repository(tmp_path / "db.sqlite") as repository:
        await repository.put_cached_transcription("key:empty", empty)
        cached = await repository.get_cached_transcription("key:empty")

    assert cached == empty
    assert cached is not None
    assert cached.linhas == []
    assert cached.observacoes_visuais == []


def _stored_file(original_filename: str, sha256: str) -> StoredFile:
    return StoredFile(
        storage_path=f"/tmp/uploads/{sha256}.bin",
        sha256=sha256,
        original_filename=original_filename,
    )


async def test_save_document_inserts_two_files_in_position_order(tmp_path: Path) -> None:
    """PERS-04: a document groups its files in list order."""
    db_path = tmp_path / "db.sqlite"
    first = _stored_file("pagina-1.png", "a" * 64)
    second = _stored_file("pagina-2.png", "b" * 64)

    async with open_repository(db_path) as repository:
        document_id = await repository.save_document(kind="response", files=[first, second])
        assert isinstance(document_id, int)
        with pytest.raises(ValueError):
            await repository.save_document(kind="unknown", files=[])

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT position, storage_path
            FROM document_files
            WHERE document_id = ?
            ORDER BY position
            """,
            (document_id,),
        ) as cursor:
            rows = await cursor.fetchall()

    assert [int(row[0]) for row in rows] == [0, 1]
    assert [str(row[1]) for row in rows] == [first.storage_path, second.storage_path]


async def test_get_document_returns_stored_document_with_ordered_files(tmp_path: Path) -> None:
    """PERS-04: the stored document comes back with its ordered file references."""
    first = _stored_file("pagina-1.png", "a" * 64)
    second = _stored_file("pagina-2.png", "b" * 64)

    async with open_repository(tmp_path / "db.sqlite") as repository:
        document_id = await repository.save_document(kind="answer_key", files=[first, second])
        document = await repository.get_document(document_id)

    assert isinstance(document, DocumentRecord)
    assert document is not None
    assert document.id == document_id
    assert document.kind == "answer_key"
    assert isinstance(document.files, tuple)
    assert len(document.files) == 2
    assert isinstance(document.files[0], FileRecord)
    assert [file.position for file in document.files] == [0, 1]
    assert document.files[0].storage_path == first.storage_path
    assert document.files[1].storage_path == second.storage_path
    assert document.files[0].sha256 == first.sha256
    assert document.files[1].sha256 == second.sha256
    assert document.files[0].original_filename == "pagina-1.png"
    assert document.files[1].original_filename == "pagina-2.png"


async def test_stored_sha256_values_are_64_hex_chars(tmp_path: Path) -> None:
    """PERS-04: every stored file records a full SHA-256 hex digest."""
    first = _stored_file("pagina-1.png", "a" * 64)
    second = _stored_file("pagina-2.png", "b" * 64)

    async with open_repository(tmp_path / "db.sqlite") as repository:
        document_id = await repository.save_document(kind="statement", files=[first, second])
        document = await repository.get_document(document_id)

    assert document is not None
    assert len(document.files) == 2
    for file in document.files:
        assert len(file.sha256) == 64
        assert all(char in "0123456789abcdef" for char in file.sha256)


async def test_document_tables_have_no_bytes_column(tmp_path: Path) -> None:
    """PERS-04: the DB stores references and checksums only, never document bytes."""
    db_path = tmp_path / "db.sqlite"
    stored = _stored_file("pagina-1.png", "a" * 64)

    async with open_repository(db_path) as repository:
        await repository.save_document(kind="response", files=[stored])

    async with aiosqlite.connect(db_path) as conn:
        column_sets: dict[str, set[str]] = {}
        for table in ("documents", "document_files"):
            async with conn.execute(f"PRAGMA table_info({table})") as cursor:
                column_sets[table] = {str(row[1]) for row in await cursor.fetchall()}

    assert column_sets["documents"] == {"id", "kind", "created_at"}
    assert column_sets["document_files"] == {
        "id",
        "document_id",
        "position",
        "storage_path",
        "sha256",
        "original_filename",
    }
    assert "blob" not in column_sets["documents"]
    assert "blob" not in column_sets["document_files"]
    assert "bytes" not in column_sets["documents"]
    assert "bytes" not in column_sets["document_files"]
