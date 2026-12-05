"""Integration tests for the GET /api/v1/history endpoints."""

from __future__ import annotations

import asyncio
import io
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.main import create_app
from src.core.config import Settings
from src.db import repository as repository_module
from src.db.repository import open_repository
from src.db.storage import save_document_file
from src.gateway.client import GatewayClient
from src.pipeline.evaluator import Feedback, KeySource, QuestionResult, StepFeedback
from src.pipeline.questions import Question
from src.pipeline.transcriber import Transcription, TranscriptionLine

pytestmark = pytest.mark.integration

MODEL = "deepseek-flash"


@pytest.fixture
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point uploads and the database at the throwaway directory."""
    monkeypatch.setattr(repository_module, "get_data_dir", lambda: tmp_path)
    return tmp_path / "api.db"


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    """Serve the API against the throwaway store."""
    app = create_app(
        db_path=db_path,
        gateway_client=cast(GatewayClient, object()),
        settings=Settings(ocr_model=MODEL, stem_grader_model=MODEL),
    )
    with TestClient(app) as test_client:
        yield test_client


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _transcription(*texts: str) -> Transcription:
    return Transcription(
        linhas=[
            TranscriptionLine(numero=index + 1, texto=text) for index, text in enumerate(texts)
        ],
        total_linhas_validas=len(texts),
    )


def _question_result() -> QuestionResult:
    return QuestionResult(
        label="1",
        key_source=KeySource.UPLOADED,
        score=2.0,
        max_score=2.0,
        steps=[
            StepFeedback(
                step=1,
                title="Dedução",
                maximum_points=2.0,
                awarded_points=2.0,
                rationale="Etapa correta.",
            )
        ],
        feedback=Feedback(gaps="Excelente."),
    )


def _seed_session(db_path: Path, *, created_at: str) -> int:
    async def _run() -> int:
        async with open_repository(db_path) as repository:
            stored = [save_document_file(_png_bytes(), original_filename="resposta.png")]
            document_id = await repository.save_document(kind="response", files=stored)
            return await repository.create_session(
                response_document_id=document_id,
                response_transcription=_transcription("1. x = 2"),
                answer_key_transcription=_transcription("1. x = 2"),
                questions=[Question(label="1", texto="Resolva a equação.")],
                response_sections={"1": "1. x = 2"},
                answer_key_sections={"1": "1. x = 2"},
                results=[_question_result()],
                created_at=created_at,
            )

    return asyncio.run(_run())


def test_history_lists_sessions_newest_first(client: TestClient, db_path: Path) -> None:
    """API-14: the history list returns every session newest-first."""
    first = _seed_session(db_path, created_at="2026-12-04T10:00:00")
    second = _seed_session(db_path, created_at="2026-12-04T11:00:00")

    response = client.get("/api/v1/history")

    assert response.status_code == 200
    items = response.json()
    assert [item["id"] for item in items] == [second, first]
    assert items[0]["created_at"] == "2026-12-04T11:00:00"
    assert items[0]["total_score"] == 2.0
    assert items[1]["total_score"] == 2.0


def test_history_is_empty_without_sessions(client: TestClient) -> None:
    """API-14: an empty store returns an empty list."""
    response = client.get("/api/v1/history")

    assert response.status_code == 200
    assert response.json() == []


def test_history_record_returns_documents_questions_and_results(
    client: TestClient, db_path: Path
) -> None:
    """API-14: a single record carries document refs, matched questions, and results."""
    session_id = _seed_session(db_path, created_at="2026-12-04T10:00:00")

    response = client.get(f"/api/v1/history/{session_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == session_id
    assert body["created_at"] == "2026-12-04T10:00:00"
    assert body["response_document"]["kind"] == "response"
    assert body["response_document"]["files"] == [
        {"position": 1, "original_filename": "resposta.png"}
    ]
    assert body["statement_document"] is None
    assert body["answer_key_document"] is None
    assert body["questions"] == [
        {
            "label": "1",
            "text": "Resolva a equação.",
            "response_section": "1. x = 2",
            "answer_key_section": "1. x = 2",
        }
    ]
    assert [result["label"] for result in body["results"]] == ["1"]
    assert [result["score"] for result in body["results"]] == [2.0]
    assert [result["max_score"] for result in body["results"]] == [2.0]
    assert [result["key_source"] for result in body["results"]] == ["uploaded"]


def test_unknown_history_record_is_not_found(client: TestClient) -> None:
    """API-14 edge: an unknown record id returns 404."""
    response = client.get("/api/v1/history/9999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Registro não encontrado."}
