"""Integration tests for POST /api/v1/transcribe."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pymupdf as fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.main import create_app
from src.core.config import Settings
from src.db import repository as repository_module
from src.gateway.client import GatewayClient
from src.pipeline.transcriber import Transcription, TranscriptionLine

pytestmark = pytest.mark.integration

OCR_MODEL = "deepseek-flash"


class FakeTranscribeClient:
    """Return one enumerated line per page and count the OCR calls."""

    def __init__(self) -> None:
        self.calls = 0
        self.last_messages: Any = None

    async def complete(
        self,
        messages: Any,
        *,
        model: str,
        response_model: Any = None,
        supports_structured_outputs: bool = False,
    ) -> Transcription:
        self.calls += 1
        self.last_messages = messages
        return Transcription(
            linhas=[TranscriptionLine(numero=1, texto=f"{self.calls}. Questão {self.calls}")],
            total_linhas_validas=1,
        )


@pytest.fixture
def fake_client() -> FakeTranscribeClient:
    """A gateway double that never touches the network."""
    return FakeTranscribeClient()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_client: FakeTranscribeClient,
) -> Iterator[TestClient]:
    """Serve the API against a throwaway database and uploads directory."""
    monkeypatch.setattr(repository_module, "get_data_dir", lambda: tmp_path)
    app = create_app(
        db_path=tmp_path / "api.db",
        gateway_client=cast(GatewayClient, fake_client),
        settings=Settings(ocr_model=OCR_MODEL, stem_grader_model=OCR_MODEL),
    )
    with TestClient(app) as test_client:
        yield test_client


def _png_bytes(*, size: tuple[int, int] = (32, 32)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _pdf_bytes() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Questao 1")
    try:
        return document.tobytes()
    finally:
        document.close()


def _files(*uploads: tuple[str, bytes, str]) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", upload) for upload in uploads]


def test_image_upload_returns_a_transcription_response(client: TestClient) -> None:
    """API-06: an image upload is transcribed and persisted as a document."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("resposta.png", _png_bytes(), "image/png")),
        data={"document_type": "response"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] > 0
    assert body["document_type"] == "response"
    assert [line["texto"] for line in body["transcription"]["linhas"]] == ["1. Questão 1"]
    assert body["transcription"]["total_linhas_validas"] == 1
    assert body["questions"] is None


def test_pdf_upload_returns_a_transcription_response(client: TestClient) -> None:
    """API-06: a PDF upload is rasterized and transcribed."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("resposta.pdf", _pdf_bytes(), "application/pdf")),
        data={"document_type": "response"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] > 0
    assert body["document_type"] == "response"
    assert len(body["transcription"]["linhas"]) == 1


def test_two_files_merge_into_one_transcription_in_order(client: TestClient) -> None:
    """API-06: multiple uploads become one document whose lines keep upload order."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(
            ("pagina-1.png", _png_bytes(), "image/png"),
            ("pagina-2.png", _png_bytes(), "image/png"),
        ),
        data={"document_type": "response"},
    )

    assert response.status_code == 200
    body = response.json()
    assert [line["texto"] for line in body["transcription"]["linhas"]] == [
        "1. Questão 1",
        "2. Questão 2",
    ]
    assert body["transcription"]["total_linhas_validas"] == 2


def test_statement_upload_includes_detected_questions(client: TestClient) -> None:
    """API-07: a statement response carries the detected questions."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("enunciado.png", _png_bytes(), "image/png")),
        data={"document_type": "statement"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_type"] == "statement"
    assert body["questions"] is not None
    assert [question["label"] for question in body["questions"]] == ["1"]
    assert [question["texto"] for question in body["questions"]] == ["1. Questão 1"]


def test_answer_key_upload_returns_editable_lines(client: TestClient) -> None:
    """API-08: the answer key is transcribed exactly like the response."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("gabarito.png", _png_bytes(), "image/png")),
        data={"document_type": "answer_key"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_type"] == "answer_key"
    assert body["questions"] is None
    assert [line["texto"] for line in body["transcription"]["linhas"]] == ["1. Questão 1"]


def test_second_identical_upload_hits_the_cache(
    client: TestClient, fake_client: FakeTranscribeClient
) -> None:
    """API-06: an identical document is served from the OCR cache without a model call."""
    files = _files(("resposta.png", _png_bytes(), "image/png"))

    first = client.post("/api/v1/transcribe", files=files, data={"document_type": "response"})
    second = client.post("/api/v1/transcribe", files=files, data={"document_type": "response"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["transcription"] == second.json()["transcription"]
    assert fake_client.calls == 1


def test_ignore_drafts_flag_forwards_the_rule_to_the_transcriber(
    client: TestClient, fake_client: FakeTranscribeClient
) -> None:
    """DRFT-02: ignore_drafts=true adds the draft rule and reports caixa_isolada."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("resposta.png", _png_bytes(), "image/png")),
        data={"document_type": "response", "ignore_drafts": "true"},
    )

    assert response.status_code == 200
    system_content = fake_client.last_messages[0]["content"]
    assert "caixa_isolada" in system_content
    assert response.json()["transcription"]["caixa_isolada"] is False


def test_default_request_omits_the_draft_rule(
    client: TestClient, fake_client: FakeTranscribeClient
) -> None:
    """DRFT-02: the default request keeps the current full-page transcription."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("resposta.png", _png_bytes(), "image/png")),
        data={"document_type": "response"},
    )

    assert response.status_code == 200
    system_content = fake_client.last_messages[0]["content"]
    assert "caixa_isolada" not in system_content
    assert response.json()["transcription"]["caixa_isolada"] is None


def test_draft_flag_does_not_share_the_cache_key(
    client: TestClient, fake_client: FakeTranscribeClient
) -> None:
    """DRFT-02 edge: the same image with different flags is transcribed twice."""
    files = _files(("resposta.png", _png_bytes(), "image/png"))

    default = client.post("/api/v1/transcribe", files=files, data={"document_type": "response"})
    filtered = client.post(
        "/api/v1/transcribe",
        files=files,
        data={"document_type": "response", "ignore_drafts": "true"},
    )

    assert default.status_code == 200
    assert filtered.status_code == 200
    assert fake_client.calls == 2


def test_undecodable_upload_is_rejected(client: TestClient) -> None:
    """API-06 edge: bytes that are neither image nor PDF are rejected with 400."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("arquivo.png", b"isto nao e uma imagem", "image/png")),
        data={"document_type": "response"},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Documento inválido ou ilegível."}


def test_oversized_image_is_rejected(client: TestClient) -> None:
    """API-05/API-06 edge: an image above the dimension cap is rejected with 400."""
    response = client.post(
        "/api/v1/transcribe",
        files=_files(("grande.png", _png_bytes(size=(8001, 10)), "image/png")),
        data={"document_type": "response"},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Imagem excede o limite permitido."}
