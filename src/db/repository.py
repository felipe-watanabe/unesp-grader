"""SQLite persistence: storage paths and the repository connection lifecycle."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import aiosqlite
import platformdirs

from src.pipeline.evaluator import Feedback, KeySource, QuestionResult, StepFeedback
from src.pipeline.questions import Question
from src.pipeline.transcriber import Transcription

if TYPE_CHECKING:
    from src.db.storage import StoredFile

# The single writer for the process: every write method acquires this lock so
# concurrent tasks never interleave a multi-statement write.
_WRITE_LOCK = asyncio.Lock()

SCHEMA_VERSION = 2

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
    answer_key_section TEXT,
    enunciado TEXT NOT NULL DEFAULT ''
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
    feedback_json TEXT NOT NULL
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


async def _migrate_v1_to_v2(conn: aiosqlite.Connection) -> None:
    """Add the per-question ``enunciado`` and store the structured feedback as JSON.

    The ``feedback`` column from schema v1 held a free-form string; it is renamed to
    ``feedback_json`` and each value is rewritten to the new three-part JSON shape,
    preserving the old text as the ``gaps`` part.
    """
    await conn.execute("ALTER TABLE questions ADD COLUMN enunciado TEXT NOT NULL DEFAULT ''")
    await conn.execute("ALTER TABLE question_results RENAME COLUMN feedback TO feedback_json")
    async with conn.execute("SELECT id, feedback_json FROM question_results") as cursor:
        rows = list(await cursor.fetchall())
    for row_id, old_feedback in rows:
        payload = json.dumps(
            {"strengths": "", "gaps": str(old_feedback or ""), "study_guidance": ""},
            ensure_ascii=False,
        )
        await conn.execute(
            "UPDATE question_results SET feedback_json = ? WHERE id = ?",
            (payload, int(row_id)),
        )
    await conn.commit()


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
    elif version == 1:
        await _migrate_v1_to_v2(conn)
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


_VALID_DOCUMENT_KINDS = frozenset({"response", "statement", "answer_key"})


@dataclass(frozen=True)
class FileRecord:
    """One stored file belonging to a document."""

    id: int
    position: int
    storage_path: str
    sha256: str
    original_filename: str


@dataclass(frozen=True)
class DocumentRecord:
    """A logical document composed of one or more ordered files."""

    id: int
    kind: str
    files: tuple[FileRecord, ...]


@dataclass(frozen=True)
class QuestionRecord:
    """A stored question with its matched content sections."""

    label: str
    text: str
    response_section: str
    answer_key_section: str | None
    enunciado: str = ""


@dataclass(frozen=True)
class SessionSummary:
    """One row of the session history list."""

    id: int
    created_at: str
    total_score: float


@dataclass(frozen=True)
class SessionRecord:
    """A full stored grading session."""

    id: int
    created_at: str
    response_document: DocumentRecord | None
    statement_document: DocumentRecord | None
    answer_key_document: DocumentRecord | None
    response_transcription: Transcription | None
    statement_transcription: Transcription | None
    answer_key_transcription: Transcription | None
    questions: list[QuestionRecord]
    results: list[QuestionResult]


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

    async def save_document(self, *, kind: str, files: list[StoredFile]) -> int:
        """Store a logical document and its ordered files, returning its id."""
        if kind not in _VALID_DOCUMENT_KINDS:
            raise ValueError(f"Tipo de documento inválido: {kind!r}.")
        conn = self._connection()
        created_at = datetime.now(UTC).isoformat()
        async with self._write_lock:
            try:
                cursor = await conn.execute(
                    "INSERT INTO documents (kind, created_at) VALUES (?, ?)",
                    (kind, created_at),
                )
                document_id = cursor.lastrowid
                assert document_id is not None
                await conn.executemany(
                    """
                    INSERT INTO document_files
                        (document_id, position, storage_path, sha256, original_filename)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            document_id,
                            position,
                            stored.storage_path,
                            stored.sha256,
                            stored.original_filename,
                        )
                        for position, stored in enumerate(files)
                    ],
                )
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise
        return document_id

    async def get_document(self, document_id: int) -> DocumentRecord | None:
        """Return the document with its files ordered by position, or ``None``."""
        conn = self._connection()
        async with conn.execute(
            "SELECT id, kind FROM documents WHERE id = ?",
            (document_id,),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        async with conn.execute(
            """
            SELECT id, position, storage_path, sha256, original_filename
            FROM document_files
            WHERE document_id = ?
            ORDER BY position, id
            """,
            (document_id,),
        ) as cursor:
            file_rows = await cursor.fetchall()
        files = tuple(
            FileRecord(
                id=int(file_row[0]),
                position=int(file_row[1]),
                storage_path=str(file_row[2]),
                sha256=str(file_row[3]),
                original_filename=str(file_row[4]),
            )
            for file_row in file_rows
        )
        return DocumentRecord(id=int(row[0]), kind=str(row[1]), files=files)

    async def _insert_questions(
        self,
        conn: aiosqlite.Connection,
        session_id: int,
        questions: list[Question],
        response_sections: dict[str, str],
        answer_key_sections: dict[str, str],
    ) -> dict[str, int]:
        """Insert the question rows without taking the lock or committing."""
        question_ids: dict[str, int] = {}
        for position, question in enumerate(questions):
            cursor = await conn.execute(
                """
                INSERT INTO questions
                    (session_id, position, label, text, response_section, answer_key_section,
                     enunciado)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    position,
                    question.label,
                    question.texto,
                    response_sections.get(question.label, ""),
                    answer_key_sections.get(question.label),
                    question.enunciado,
                ),
            )
            question_id = cursor.lastrowid
            assert question_id is not None
            question_ids[question.label] = question_id
        return question_ids

    async def _insert_question_results(
        self,
        conn: aiosqlite.Connection,
        session_id: int,
        results: list[QuestionResult],
        question_ids: dict[str, int],
    ) -> None:
        """Insert the result rows without taking the lock or committing."""
        await conn.executemany(
            """
            INSERT INTO question_results
                (session_id, question_id, key_source, derived_answer, score,
                 max_score, steps_json, feedback_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    question_ids[result.label],
                    result.key_source.value,
                    result.derived_answer,
                    result.score,
                    result.max_score,
                    json.dumps(
                        [step.model_dump() for step in result.steps],
                        ensure_ascii=False,
                    ),
                    result.feedback.model_dump_json(),
                )
                for result in results
            ],
        )

    async def save_questions(
        self,
        session_id: int,
        questions: list[Question],
        response_sections: dict[str, str],
        answer_key_sections: dict[str, str],
    ) -> dict[str, int]:
        """Store the detected questions and their matched sections, keyed by label."""
        conn = self._connection()
        async with self._write_lock:
            try:
                question_ids = await self._insert_questions(
                    conn, session_id, questions, response_sections, answer_key_sections
                )
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise
        return question_ids

    async def save_question_results(
        self,
        session_id: int,
        results: list[QuestionResult],
        question_ids: dict[str, int],
    ) -> None:
        """Store one result per question, linked to its question by label."""
        conn = self._connection()
        async with self._write_lock:
            try:
                await self._insert_question_results(conn, session_id, results, question_ids)
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise

    async def create_session(
        self,
        *,
        response_document_id: int | None = None,
        statement_document_id: int | None = None,
        answer_key_document_id: int | None = None,
        response_transcription: Transcription,
        statement_transcription: Transcription | None = None,
        answer_key_transcription: Transcription | None = None,
        questions: list[Question],
        response_sections: dict[str, str],
        answer_key_sections: dict[str, str],
        results: list[QuestionResult] | None = None,
        created_at: str | None = None,
    ) -> int:
        """Record a full grading session, returning the new session id."""
        conn = self._connection()
        created = created_at if created_at is not None else datetime.now(UTC).isoformat()
        async with self._write_lock:
            try:
                cursor = await conn.execute(
                    """
                    INSERT INTO sessions
                        (created_at, response_document_id, statement_document_id,
                         answer_key_document_id, response_transcription_json,
                         statement_transcription_json, answer_key_transcription_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        created,
                        response_document_id,
                        statement_document_id,
                        answer_key_document_id,
                        response_transcription.model_dump_json(),
                        statement_transcription.model_dump_json()
                        if statement_transcription is not None
                        else None,
                        answer_key_transcription.model_dump_json()
                        if answer_key_transcription is not None
                        else None,
                    ),
                )
                session_id = cursor.lastrowid
                assert session_id is not None
                question_ids = await self._insert_questions(
                    conn, session_id, questions, response_sections, answer_key_sections
                )
                if results:
                    await self._insert_question_results(conn, session_id, results, question_ids)
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise
        return session_id

    async def _optional_document(self, document_id: int | None) -> DocumentRecord | None:
        """Return the document for ``document_id``, or ``None`` when it is null."""
        if document_id is None:
            return None
        return await self.get_document(int(document_id))

    async def list_sessions(self) -> list[SessionSummary]:
        """Return every session newest-first with its summed total score."""
        conn = self._connection()
        async with conn.execute(
            """
            SELECT s.id, s.created_at, COALESCE(SUM(qr.score), 0.0) AS total_score
            FROM sessions AS s
            LEFT JOIN question_results AS qr ON qr.session_id = s.id
            GROUP BY s.id
            ORDER BY s.id DESC
            """
        ) as cursor:
            rows = list(await cursor.fetchall())
        return [
            SessionSummary(
                id=int(row[0]),
                created_at=str(row[1]),
                total_score=float(row[2]),
            )
            for row in rows
        ]

    async def get_session(self, session_id: int) -> SessionRecord | None:
        """Return the full session record, or ``None`` for an unknown id."""
        conn = self._connection()
        async with conn.execute(
            """
            SELECT created_at, response_document_id, statement_document_id,
                   answer_key_document_id, response_transcription_json,
                   statement_transcription_json, answer_key_transcription_json
            FROM sessions
            WHERE id = ?
            """,
            (session_id,),
        ) as cursor:
            session_row = await cursor.fetchone()
        if session_row is None:
            return None

        response_document = await self._optional_document(session_row[1])
        statement_document = await self._optional_document(session_row[2])
        answer_key_document = await self._optional_document(session_row[3])
        statement_transcription = (
            Transcription.model_validate_json(str(session_row[5]))
            if session_row[5] is not None
            else None
        )
        answer_key_transcription = (
            Transcription.model_validate_json(str(session_row[6]))
            if session_row[6] is not None
            else None
        )

        async with conn.execute(
            """
            SELECT label, text, response_section, answer_key_section, enunciado
            FROM questions
            WHERE session_id = ?
            ORDER BY position, id
            """,
            (session_id,),
        ) as cursor:
            question_rows = list(await cursor.fetchall())
        questions = [
            QuestionRecord(
                label=str(row[0]),
                text=str(row[1]),
                response_section=str(row[2]),
                answer_key_section=str(row[3]) if row[3] is not None else None,
                enunciado=str(row[4]),
            )
            for row in question_rows
        ]

        async with conn.execute(
            """
            SELECT q.label, qr.key_source, qr.derived_answer, qr.score,
                   qr.max_score, qr.steps_json, qr.feedback_json
            FROM question_results AS qr
            JOIN questions AS q ON q.id = qr.question_id
            WHERE qr.session_id = ?
            ORDER BY q.position, qr.id
            """,
            (session_id,),
        ) as cursor:
            result_rows = list(await cursor.fetchall())
        results = [
            QuestionResult(
                label=str(row[0]),
                key_source=KeySource(str(row[1])),
                derived_answer=str(row[2]) if row[2] is not None else None,
                score=float(row[3]),
                max_score=float(row[4]),
                steps=[StepFeedback.model_validate(step) for step in json.loads(str(row[5]))],
                feedback=Feedback.model_validate_json(str(row[6])),
            )
            for row in result_rows
        ]

        return SessionRecord(
            id=session_id,
            created_at=str(session_row[0]),
            response_document=response_document,
            statement_document=statement_document,
            answer_key_document=answer_key_document,
            response_transcription=Transcription.model_validate_json(str(session_row[4])),
            statement_transcription=statement_transcription,
            answer_key_transcription=answer_key_transcription,
            questions=questions,
            results=results,
        )


@asynccontextmanager
async def open_repository(path: Path | None = None) -> AsyncIterator[Repository]:
    """Yield a connected repository and close it on exit."""
    repository = Repository(path)
    await repository.connect()
    try:
        yield repository
    finally:
        await repository.close()
