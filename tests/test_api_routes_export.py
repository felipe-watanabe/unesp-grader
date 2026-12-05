"""Integration tests for GET /api/v1/history/{record_id}/export."""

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


def _seed_session(db_path: Path) -> int:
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
                results=[
                    QuestionResult(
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
                ],
            )

    return asyncio.run(_run())


def test_export_pdf_streams_a_pdf_report(client: TestClient, db_path: Path) -> None:
    """API-12: format=pdf returns a PDF document."""
    session_id = _seed_session(db_path)

    response = client.get(f"/api/v1/history/{session_id}/export", params={"format": "pdf"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content.startswith(b"%PDF")


def test_export_markdown_streams_a_markdown_report(client: TestClient, db_path: Path) -> None:
    """API-12: format=md returns a non-empty Markdown document."""
    session_id = _seed_session(db_path)

    response = client.get(f"/api/v1/history/{session_id}/export", params={"format": "md"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "Relatório de Correção" in response.text
    # The statement's period is Markdown-escaped (08-export contract), so assert
    # the escaped form rather than the raw `Resolva a equação.`.
    assert "Resolva a equação\\." in response.text


def test_export_rejects_an_unsupported_format(client: TestClient, db_path: Path) -> None:
    """API-12 edge: an unsupported format returns 400."""
    session_id = _seed_session(db_path)

    response = client.get(f"/api/v1/history/{session_id}/export", params={"format": "docx"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Formato inválido. Use 'pdf' ou 'md'."}


def test_export_unknown_record_is_not_found(client: TestClient) -> None:
    """API-12 edge: an unknown record id returns 404."""
    response = client.get("/api/v1/history/9999/export", params={"format": "pdf"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Registro não encontrado."}
