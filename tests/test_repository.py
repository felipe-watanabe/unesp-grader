"""Integration tests for the SQLite repository connection lifecycle (PERS-01)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import aiosqlite
import platformdirs
import pytest

from src.db.repository import (
    SCHEMA_VERSION,
    DocumentRecord,
    FileRecord,
    QuestionRecord,
    Repository,
    SchemaVersionError,
    SessionRecord,
    SessionSummary,
    get_data_dir,
    get_db_path,
    get_uploads_dir,
    open_repository,
)
from src.db.storage import StoredFile
from src.pipeline.evaluator import Feedback, KeySource, QuestionResult, StepFeedback
from src.pipeline.questions import Question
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
    assert get_data_dir() == Path(platformdirs.user_data_dir("unesp-grader"))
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


async def test_migrate_v1_to_v2_preserves_data(tmp_path: Path) -> None:
    """PERS-08: a v1 database is migrated to v2, backfilling feedback and enunciado."""
    db_path = tmp_path / "db.sqlite"
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript(
            """
            CREATE TABLE questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                position INTEGER NOT NULL,
                label TEXT NOT NULL,
                text TEXT NOT NULL,
                response_section TEXT NOT NULL,
                answer_key_section TEXT
            );
            CREATE TABLE question_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                key_source TEXT NOT NULL,
                derived_answer TEXT,
                score REAL NOT NULL,
                max_score REAL NOT NULL,
                steps_json TEXT NOT NULL,
                feedback TEXT NOT NULL
            );
            """
        )
        await conn.execute(
            "INSERT INTO questions (session_id, position, label, text, response_section) "
            "VALUES (1, 0, '1', 'Questão um', 'resposta')"
        )
        await conn.execute(
            "INSERT INTO question_results "
            "(session_id, question_id, key_source, score, max_score, steps_json, feedback) "
            "VALUES (1, 1, 'uploaded', 1.5, 2.0, '[]', 'Bom trabalho.')"
        )
        await conn.execute("PRAGMA user_version = 1")
        await conn.commit()

    async with open_repository(db_path):
        pass

    assert await _read_user_version(db_path) == SCHEMA_VERSION
    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute("SELECT enunciado FROM questions WHERE label = '1'") as cursor:
            row = await cursor.fetchone()
        assert row is not None
        assert str(row[0]) == ""

        async with conn.execute(
            "SELECT feedback_json FROM question_results WHERE question_id = 1"
        ) as cursor:
            row = await cursor.fetchone()
        assert row is not None
        assert json.loads(str(row[0])) == {
            "strengths": "",
            "gaps": "Bom trabalho.",
            "study_guidance": "",
        }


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


async def _insert_session_row(db_path: Path) -> int:
    """Insert a minimal session row so questions have a valid parent."""
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.execute(
            "INSERT INTO sessions (created_at, response_transcription_json) VALUES (?, ?)",
            (
                "2026-01-01T00:00:00+00:00",
                Transcription(linhas=[], total_linhas_validas=0).model_dump_json(),
            ),
        )
        await conn.commit()
        session_id = cursor.lastrowid
    assert session_id is not None
    return int(session_id)


def _questions() -> list[Question]:
    return [Question(label="1", texto="Questão um"), Question(label="2", texto="Questão dois")]


def _step(
    awarded: float = 1.5,
    maximum: float = 2.0,
    rationale: str = "Dedução correta",
) -> StepFeedback:
    return StepFeedback(
        step=1,
        title="Dedução",
        maximum_points=maximum,
        awarded_points=awarded,
        rationale=rationale,
    )


def _result(
    label: str,
    *,
    key_source: KeySource = KeySource.UPLOADED,
    derived_answer: str | None = None,
    score: float = 1.5,
    max_score: float = 2.0,
    steps: list[StepFeedback] | None = None,
    feedback: Feedback | None = None,
) -> QuestionResult:
    return QuestionResult(
        label=label,
        key_source=key_source,
        derived_answer=derived_answer,
        score=score,
        max_score=max_score,
        steps=steps if steps is not None else [_step()],
        feedback=feedback if feedback is not None else Feedback(gaps="Bom trabalho."),
    )


async def test_save_questions_inserts_questions_in_order(tmp_path: Path) -> None:
    """PERS-06: questions are stored in list order and returned keyed by label."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id,
            _questions(),
            {"1": "resposta 1", "2": "resposta 2"},
            {"1": "gabarito 1", "2": "gabarito 2"},
        )

    assert set(question_ids) == {"1", "2"}
    assert question_ids["1"] < question_ids["2"]
    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT id, position, label, text
            FROM questions
            WHERE session_id = ?
            ORDER BY position
            """,
            (session_id,),
        ) as cursor:
            rows = list(await cursor.fetchall())

    assert [int(row[1]) for row in rows] == [0, 1]
    assert [str(row[2]) for row in rows] == ["1", "2"]
    assert [str(row[3]) for row in rows] == ["Questão um", "Questão dois"]
    assert question_ids["1"] == int(rows[0][0])
    assert question_ids["2"] == int(rows[1][0])


async def test_save_questions_stores_matched_sections(tmp_path: Path) -> None:
    """PERS-06: content sections are matched per label; missing ones default safely."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        await repository.save_questions(
            session_id,
            _questions(),
            {"1": "resposta 1"},
            {"1": "gabarito 1"},
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT label, response_section, answer_key_section
            FROM questions
            WHERE session_id = ?
            ORDER BY position
            """,
            (session_id,),
        ) as cursor:
            rows = list(await cursor.fetchall())

    assert (str(rows[0][0]), str(rows[0][1]), str(rows[0][2])) == (
        "1",
        "resposta 1",
        "gabarito 1",
    )
    assert (str(rows[1][0]), str(rows[1][1]), rows[1][2]) == ("2", "", None)


async def test_save_question_results_links_results_to_questions_by_label(tmp_path: Path) -> None:
    """PERS-07: each result points at the question carrying the same label, even reordered."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id,
            _questions(),
            {"1": "resposta 1", "2": "resposta 2"},
            {"1": "gabarito 1", "2": "gabarito 2"},
        )
        await repository.save_question_results(
            session_id,
            [_result("2", score=0.5), _result("1", score=1.5)],
            question_ids,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT qr.question_id, q.label, qr.score
            FROM question_results AS qr
            JOIN questions AS q ON q.id = qr.question_id
            WHERE qr.session_id = ?
            ORDER BY q.position
            """,
            (session_id,),
        ) as cursor:
            rows = list(await cursor.fetchall())

    assert len(rows) == 2
    assert (int(rows[0][0]), str(rows[0][1]), float(rows[0][2])) == (
        question_ids["1"],
        "1",
        1.5,
    )
    assert (int(rows[1][0]), str(rows[1][1]), float(rows[1][2])) == (
        question_ids["2"],
        "2",
        0.5,
    )


async def test_result_steps_round_trip_through_json(tmp_path: Path) -> None:
    """PERS-07: partial credit and per-step rationale survive the JSON column."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id, _questions(), {"1": "r1", "2": "r2"}, {"1": "k1", "2": "k2"}
        )
        await repository.save_question_results(
            session_id,
            [_result("1", steps=[_step(awarded=1.5, maximum=2.0)])],
            question_ids,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT steps_json FROM question_results WHERE session_id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()

    assert row is not None
    steps = json.loads(str(row[0]))
    assert len(steps) == 1
    assert steps[0]["step"] == 1
    assert steps[0]["maximum_points"] == 2.0
    assert steps[0]["awarded_points"] == 1.5
    assert steps[0]["rationale"] == "Dedução correta"


async def test_ai_derived_result_without_answer_round_trips(tmp_path: Path) -> None:
    """PERS-07: an AI-derived key stores ``ai_derived`` and a null derived answer."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id, _questions(), {"1": "", "2": ""}, {}
        )
        await repository.save_question_results(
            session_id,
            [_result("1", key_source=KeySource.AI_DERIVED, derived_answer=None)],
            question_ids,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT key_source, derived_answer FROM question_results WHERE session_id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()

    assert row is not None
    assert str(row[0]) == "ai_derived"
    assert row[1] is None


async def test_uploaded_result_with_derived_answer_round_trips(tmp_path: Path) -> None:
    """PERS-07: an uploaded key stores ``uploaded`` and its derived answer."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id, _questions(), {"1": "r1", "2": "r2"}, {"1": "k1", "2": "k2"}
        )
        await repository.save_question_results(
            session_id,
            [_result("1", key_source=KeySource.UPLOADED, derived_answer="42")],
            question_ids,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT key_source, derived_answer FROM question_results WHERE session_id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()

    assert row is not None
    assert str(row[0]) == "uploaded"
    assert str(row[1]) == "42"


async def test_special_characters_round_trip_verbatim(tmp_path: Path) -> None:
    """PERS-06/07: quotes and semicolons are stored verbatim via parameterized SQL."""
    db_path = tmp_path / "db.sqlite"
    texto = "Pergunta com 'aspas', \"duplas\" e ; ponto e vírgula"
    feedback = "Correto: 'x'; \"y\" não altera o resultado."

    async with open_repository(db_path) as repository:
        session_id = await _insert_session_row(db_path)
        question_ids = await repository.save_questions(
            session_id,
            [Question(label="1", texto=texto)],
            {"1": "resposta"},
            {"1": "gabarito"},
        )
        await repository.save_question_results(
            session_id,
            [_result("1", feedback=Feedback(gaps=feedback))],
            question_ids,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT q.text, qr.feedback_json
            FROM questions AS q
            JOIN question_results AS qr ON qr.question_id = q.id
            WHERE q.session_id = ?
            """,
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()

    assert row is not None
    assert str(row[0]) == texto
    assert Feedback.model_validate_json(str(row[1])).gaps == feedback


async def _count_rows(conn: aiosqlite.Connection, table: str, session_id: int) -> int:
    async with conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE session_id = ?",
        (session_id,),
    ) as cursor:
        row = await cursor.fetchone()
    assert row is not None
    return int(row[0])


async def test_create_session_persists_full_grade(tmp_path: Path) -> None:
    """PERS-04/05/06/07: a full session stores documents, questions, and results."""
    db_path = tmp_path / "db.sqlite"
    response_transcription = _transcription()
    statement_transcription = Transcription(
        linhas=[TranscriptionLine(numero=1, texto="Enunciado")], total_linhas_validas=1
    )

    async with open_repository(db_path) as repository:
        response_doc = await repository.save_document(
            kind="response", files=[_stored_file("resposta.png", "a" * 64)]
        )
        statement_doc = await repository.save_document(
            kind="statement", files=[_stored_file("enunciado.png", "b" * 64)]
        )
        answer_key_doc = await repository.save_document(
            kind="answer_key", files=[_stored_file("gabarito.png", "c" * 64)]
        )
        session_id = await repository.create_session(
            response_document_id=response_doc,
            statement_document_id=statement_doc,
            answer_key_document_id=answer_key_doc,
            response_transcription=response_transcription,
            statement_transcription=statement_transcription,
            questions=_questions(),
            response_sections={"1": "resposta 1", "2": "resposta 2"},
            answer_key_sections={"1": "gabarito 1", "2": "gabarito 2"},
            results=[_result("1"), _result("2", score=0.5)],
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            """
            SELECT response_document_id, statement_document_id, answer_key_document_id,
                   response_transcription_json, statement_transcription_json,
                   answer_key_transcription_json
            FROM sessions
            WHERE id = ?
            """,
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()
        question_count = await _count_rows(conn, "questions", session_id)
        result_count = await _count_rows(conn, "question_results", session_id)

    assert row is not None
    assert int(row[0]) == response_doc
    assert int(row[1]) == statement_doc
    assert int(row[2]) == answer_key_doc
    assert Transcription.model_validate_json(str(row[3])) == response_transcription
    assert Transcription.model_validate_json(str(row[4])) == statement_transcription
    assert row[5] is None
    assert question_count == 2
    assert result_count == 2


async def test_create_session_without_answer_key_records_null_reference(tmp_path: Path) -> None:
    """PERS-05: the optional answer key is recorded as a null reference."""
    db_path = tmp_path / "db.sqlite"

    async with open_repository(db_path) as repository:
        response_doc = await repository.save_document(
            kind="response", files=[_stored_file("resposta.png", "a" * 64)]
        )
        session_id = await repository.create_session(
            response_document_id=response_doc,
            response_transcription=_transcription(),
            questions=[],
            response_sections={},
            answer_key_sections={},
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT answer_key_document_id FROM sessions WHERE id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()

    assert row is not None
    assert row[0] is None


async def test_create_session_with_no_results_stores_no_result_rows(tmp_path: Path) -> None:
    """PERS-06: questions persist with the transcription even without results."""
    db_path = tmp_path / "db.sqlite"
    transcription = _transcription()

    async with open_repository(db_path) as repository:
        session_id = await repository.create_session(
            response_transcription=transcription,
            questions=_questions(),
            response_sections={"1": "r1", "2": "r2"},
            answer_key_sections={},
            results=None,
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT response_transcription_json FROM sessions WHERE id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()
        result_count = await _count_rows(conn, "question_results", session_id)

    assert row is not None
    assert Transcription.model_validate_json(str(row[0])) == transcription
    assert result_count == 0


async def test_create_session_without_questions_persists_documents(tmp_path: Path) -> None:
    """Edge case: no confirmed questions still stores documents and the transcription."""
    db_path = tmp_path / "db.sqlite"
    transcription = _transcription()

    async with open_repository(db_path) as repository:
        response_doc = await repository.save_document(
            kind="response", files=[_stored_file("resposta.png", "a" * 64)]
        )
        session_id = await repository.create_session(
            response_document_id=response_doc,
            response_transcription=transcription,
            questions=[],
            response_sections={},
            answer_key_sections={},
            results=[],
        )

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT response_document_id, response_transcription_json FROM sessions WHERE id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()
        question_count = await _count_rows(conn, "questions", session_id)
        result_count = await _count_rows(conn, "question_results", session_id)

    assert row is not None
    assert int(row[0]) == response_doc
    assert Transcription.model_validate_json(str(row[1])) == transcription
    assert question_count == 0
    assert result_count == 0


async def _build_full_session(
    repository: Repository,
    *,
    created_at: str | None = None,
    results: list[QuestionResult] | None = None,
) -> int:
    response_doc = await repository.save_document(
        kind="response", files=[_stored_file("resposta.png", "a" * 64)]
    )
    statement_doc = await repository.save_document(
        kind="statement", files=[_stored_file("enunciado.png", "b" * 64)]
    )
    answer_key_doc = await repository.save_document(
        kind="answer_key", files=[_stored_file("gabarito.png", "c" * 64)]
    )
    return await repository.create_session(
        response_document_id=response_doc,
        statement_document_id=statement_doc,
        answer_key_document_id=answer_key_doc,
        response_transcription=_transcription(),
        statement_transcription=Transcription(
            linhas=[TranscriptionLine(numero=1, texto="Enunciado")],
            total_linhas_validas=1,
        ),
        answer_key_transcription=Transcription(
            linhas=[TranscriptionLine(numero=1, texto="Gabarito")],
            total_linhas_validas=1,
        ),
        questions=_questions(),
        response_sections={"1": "resposta 1", "2": "resposta 2"},
        answer_key_sections={"1": "gabarito 1"},
        results=(
            results
            if results is not None
            else [
                _result("1", key_source=KeySource.UPLOADED, derived_answer="42", score=1.5),
                _result("2", key_source=KeySource.AI_DERIVED, score=0.5),
            ]
        ),
        created_at=created_at,
    )


async def test_list_sessions_returns_newest_first_with_total_scores(tmp_path: Path) -> None:
    """PERS-09: history lists sessions newest-first with summed scores."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        first = await _build_full_session(
            repository,
            created_at="2026-01-01T00:00:00+00:00",
            results=[_result("1", score=1.5), _result("2", score=0.5)],
        )
        second = await _build_full_session(
            repository,
            created_at="2026-02-01T00:00:00+00:00",
            results=[_result("1", score=2.0), _result("2", score=1.0)],
        )
        summaries = await repository.list_sessions()

    assert len(summaries) == 2
    assert all(isinstance(summary, SessionSummary) for summary in summaries)
    assert [summary.id for summary in summaries] == [second, first]
    assert summaries[0].created_at == "2026-02-01T00:00:00+00:00"
    assert summaries[0].total_score == 3.0
    assert summaries[1].total_score == 2.0


async def test_list_sessions_empty_database_returns_empty_list(tmp_path: Path) -> None:
    """PERS-09: an empty database has no history."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        assert await repository.list_sessions() == []


async def test_get_session_returns_full_record(tmp_path: Path) -> None:
    """PERS-09: retrieving a session returns documents, transcriptions, and results."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        session_id = await _build_full_session(repository)
        record = await repository.get_session(session_id)

    assert isinstance(record, SessionRecord)
    assert record is not None
    assert record.id == session_id
    assert record.created_at != ""
    assert record.response_document is not None
    assert record.response_document.kind == "response"
    assert len(record.response_document.files) == 1
    assert record.response_document.files[0].original_filename == "resposta.png"
    assert record.statement_document is not None
    assert record.statement_document.kind == "statement"
    assert record.answer_key_document is not None
    assert record.answer_key_document.kind == "answer_key"
    assert record.response_transcription == _transcription()
    assert record.statement_transcription is not None
    assert record.statement_transcription.linhas[0].texto == "Enunciado"
    assert record.answer_key_transcription is not None
    assert record.answer_key_transcription.linhas[0].texto == "Gabarito"
    assert [question.label for question in record.questions] == ["1", "2"]
    assert [question.text for question in record.questions] == ["Questão um", "Questão dois"]
    assert [result.label for result in record.results] == ["1", "2"]
    assert record.results[0].key_source is KeySource.UPLOADED
    assert record.results[0].derived_answer == "42"
    assert record.results[0].score == 1.5
    assert record.results[0].max_score == 2.0
    assert record.results[0].steps[0].awarded_points == 1.5
    assert record.results[0].steps[0].rationale == "Dedução correta"
    assert record.results[0].feedback.gaps == "Bom trabalho."
    assert record.results[1].key_source is KeySource.AI_DERIVED
    assert record.results[1].derived_answer is None


async def test_get_session_returns_matched_question_sections(tmp_path: Path) -> None:
    """PERS-06/09: each stored question keeps its matched content sections."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        session_id = await _build_full_session(repository)
        record = await repository.get_session(session_id)

    assert record is not None
    assert all(isinstance(question, QuestionRecord) for question in record.questions)
    sections = {
        question.label: (question.response_section, question.answer_key_section)
        for question in record.questions
    }
    assert sections == {"1": ("resposta 1", "gabarito 1"), "2": ("resposta 2", None)}


async def test_get_session_unknown_id_returns_none(tmp_path: Path) -> None:
    """PERS-09: an unknown session id resolves to no record."""
    async with open_repository(tmp_path / "db.sqlite") as repository:
        assert await repository.get_session(9999) is None
