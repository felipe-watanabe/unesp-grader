"""Integration tests for POST /api/v1/evaluate."""

from __future__ import annotations

import asyncio
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.main import create_app
from src.core.config import Settings
from src.db import repository as repository_module
from src.db.repository import open_repository
from src.db.storage import save_document_file
from src.gateway.client import GatewayClient
from src.pipeline.evaluator import Feedback, QuestionGradingResponse, StepFeedback
from src.pipeline.transcriber import Transcription, TranscriptionLine

pytestmark = pytest.mark.integration

GRADER_MODEL = "deepseek-flash"


class FakeGradeClient:
    """Grade every question with a fixed step and no network access."""

    def __init__(self) -> None:
        self.calls = 0
        self.derived_answer: str | None = None

    async def complete(
        self,
        messages: Any,
        *,
        model: str,
        response_model: Any = None,
        supports_structured_outputs: bool = False,
    ) -> QuestionGradingResponse:
        self.calls += 1
        return QuestionGradingResponse(
            steps=[
                StepFeedback(
                    step=1,
                    title="Dedução",
                    maximum_points=2.0,
                    awarded_points=1.0,
                    rationale="Etapa parcialmente correta.",
                )
            ],
            feedback=Feedback(gaps="Bom trabalho."),
            derived_answer=self.derived_answer,
        )


@pytest.fixture
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point uploads and the database at the throwaway directory."""
    monkeypatch.setattr(repository_module, "get_data_dir", lambda: tmp_path)
    return tmp_path / "api.db"


@pytest.fixture
def fake_client() -> FakeGradeClient:
    """A gateway double that never touches the network."""
    return FakeGradeClient()


@pytest.fixture
def client(db_path: Path, fake_client: FakeGradeClient) -> Iterator[TestClient]:
    """Serve the API against the throwaway store with the gateway double."""
    app = create_app(
        db_path=db_path,
        gateway_client=cast(GatewayClient, fake_client),
        settings=Settings(ocr_model=GRADER_MODEL, stem_grader_model=GRADER_MODEL),
    )
    with TestClient(app) as test_client:
        yield test_client


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _seed_document(db_path: Path, kind: str, filename: str = "documento.png") -> int:
    async def _run() -> int:
        async with open_repository(db_path) as repository:
            stored = [save_document_file(_png_bytes(), original_filename=filename)]
            return await repository.save_document(kind=kind, files=stored)

    return asyncio.run(_run())


def _transcription(*texts: str) -> Transcription:
    return Transcription(
        linhas=[
            TranscriptionLine(numero=index + 1, texto=text) for index, text in enumerate(texts)
        ],
        total_linhas_validas=len(texts),
    )


def _body(
    response_document_id: int,
    *,
    answer_key_document_id: int | None = None,
    questions: list[dict[str, Any]] | None = None,
    answer_key_lines: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "response_document_id": response_document_id,
        "response_transcription": _transcription("1. x = 2", "2. y = 3").model_dump(),
        "questions": questions
        if questions is not None
        else [
            {"label": "1", "statement": "Resolva a equação.", "max_score": 2.0},
            {"label": "2", "statement": "Calcule a área.", "max_score": 3.0},
        ],
    }
    if answer_key_document_id is not None:
        body["answer_key_document_id"] = answer_key_document_id
    if answer_key_lines is not None:
        body["answer_key_transcription"] = _transcription(*answer_key_lines).model_dump()
    return body


def test_two_questions_yield_two_separate_results(
    client: TestClient, db_path: Path, fake_client: FakeGradeClient
) -> None:
    """API-09: each confirmed question is graded separately with its own score."""
    document_id = _seed_document(db_path, "response")

    response = client.post("/api/v1/evaluate", json=_body(document_id))

    assert response.status_code == 200
    body = response.json()
    assert body["record_id"] > 0
    results = body["result"]["questions"]
    assert [result["label"] for result in results] == ["1", "2"]
    assert [result["score"] for result in results] == [1.0, 1.0]
    assert [result["max_score"] for result in results] == [2.0, 3.0]
    assert body["result"]["total_max_score"] == 5.0
    assert fake_client.calls == 2


def test_missing_max_score_is_rejected(client: TestClient, db_path: Path) -> None:
    """API-10: a question without max_score is rejected with 400."""
    document_id = _seed_document(db_path, "response")

    response = client.post(
        "/api/v1/evaluate",
        json=_body(
            document_id,
            questions=[{"label": "1", "statement": "Resolva a equação."}],
        ),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Informe a pontuação máxima da questão."


def test_zero_max_score_is_rejected(client: TestClient, db_path: Path) -> None:
    """API-10: a non-positive max_score is rejected with 400."""
    document_id = _seed_document(db_path, "response")

    response = client.post(
        "/api/v1/evaluate",
        json=_body(
            document_id,
            questions=[{"label": "1", "statement": "Resolva a equação.", "max_score": 0}],
        ),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Informe a pontuação máxima da questão."


def test_answer_key_with_wrong_document_kind_is_rejected(client: TestClient, db_path: Path) -> None:
    """API-11: a key reference whose document is not an answer key is rejected."""
    response_document_id = _seed_document(db_path, "response")
    not_a_key_id = _seed_document(db_path, "response", filename="sem-gabarito.png")

    response = client.post(
        "/api/v1/evaluate",
        json=_body(
            response_document_id,
            answer_key_document_id=not_a_key_id,
            answer_key_lines=("1. x = 2", "2. y = 3"),
        ),
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Tipo de espelho de correção não suportado."}


def test_uploaded_answer_key_sets_the_uploaded_key_source(
    client: TestClient, db_path: Path
) -> None:
    """API-09: a provided answer key is graded against the uploaded key."""
    response_document_id = _seed_document(db_path, "response")
    answer_key_document_id = _seed_document(db_path, "answer_key", filename="gabarito.png")

    response = client.post(
        "/api/v1/evaluate",
        json=_body(
            response_document_id,
            answer_key_document_id=answer_key_document_id,
            answer_key_lines=("1. x = 2", "2. y = 3"),
        ),
    )

    assert response.status_code == 200
    results = response.json()["result"]["questions"]
    assert [result["key_source"] for result in results] == ["uploaded", "uploaded"]
    assert [result["derived_answer"] for result in results] == [None, None]


def test_absent_answer_key_derives_the_answer(
    client: TestClient, db_path: Path, fake_client: FakeGradeClient
) -> None:
    """API-09: without a key, the grader derives the answer and flags it."""
    fake_client.derived_answer = "Resposta derivada pela IA."
    document_id = _seed_document(db_path, "response")

    response = client.post("/api/v1/evaluate", json=_body(document_id))

    assert response.status_code == 200
    results = response.json()["result"]["questions"]
    assert [result["key_source"] for result in results] == ["ai_derived", "ai_derived"]
    assert [result["derived_answer"] for result in results] == [
        "Resposta derivada pela IA.",
        "Resposta derivada pela IA.",
    ]


def test_unknown_response_document_is_not_found(client: TestClient) -> None:
    """API-09 edge: an unknown response document id returns 404."""
    response = client.post("/api/v1/evaluate", json=_body(9999))

    assert response.status_code == 404
    assert response.json() == {"detail": "Documento não encontrado."}
