"""Integration tests for POST /api/v1/detect-questions."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.core.config import Settings
from src.db import repository as repository_module

pytestmark = pytest.mark.integration


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Serve the API against a throwaway database."""
    monkeypatch.setattr(repository_module, "get_data_dir", lambda: tmp_path)
    app = create_app(db_path=tmp_path / "api.db", settings=Settings())
    with TestClient(app) as test_client:
        yield test_client


def test_enumerated_text_splits_into_labeled_questions(client: TestClient) -> None:
    """TXT-01: an enumerated statement yields one question per subitem."""
    response = client.post(
        "/api/v1/detect-questions",
        json={"text": "Questão 1\na) Item a.\nb) Item b."},
    )

    assert response.status_code == 200
    assert [question["label"] for question in response.json()] == ["1a", "1b"]


def test_plain_text_returns_one_unlabeled_question(client: TestClient) -> None:
    """TXT-05 edge: text without enumeration yields a single unlabeled question."""
    response = client.post("/api/v1/detect-questions", json={"text": "sem enumeração"})

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["label"] == ""


def test_missing_body_is_rejected(client: TestClient) -> None:
    """TXT-05 error: a request without a JSON body is rejected with 400."""
    response = client.post("/api/v1/detect-questions")

    assert response.status_code == 400
