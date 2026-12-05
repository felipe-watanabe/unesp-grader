"""Integration tests for GET /api/v1/health."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import router
from src.core.config import Settings
from src.db import repository as repository_module
from src.db.repository import Repository

pytestmark = pytest.mark.integration


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Serve the API router against a throwaway SQLite store."""
    monkeypatch.setattr(repository_module, "get_data_dir", lambda: tmp_path)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as test_client:
        yield test_client


def test_health_returns_the_five_contract_fields(client: TestClient) -> None:
    """API-03: health returns status, provider, keyring, DB status, and version."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "status",
        "gateway_provider",
        "keyring_backend",
        "database",
        "version",
    }
    assert body["status"] in {"ok", "degraded"}
    assert isinstance(body["gateway_provider"], str)
    assert body["keyring_backend"] in {"keyring", "env"}
    assert body["database"] in {"ok", "unavailable"}
    assert isinstance(body["version"], str)
    assert body["version"] != ""


def test_health_never_exposes_a_raw_secret(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """API-03: the provider is masked and no secret-bearing field is returned."""
    secret = "sk-super-secret-value"
    monkeypatch.setattr(
        "src.api.routes.get_settings",
        lambda: Settings(gateway_provider="deepseek", gateway_api_key=secret),
    )

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert secret not in response.text
    assert set(response.json()) == {
        "status",
        "gateway_provider",
        "keyring_backend",
        "database",
        "version",
    }
    # No field name may itself be a secret-bearing field (the provider is masked
    # to its name only; `keyring_backend` is a non-secret status, not a key).
    assert not any(
        field in {"api_key", "token", "secret", "authorization"} or field.endswith("_key")
        for field in response.json()
    )


def test_health_reports_database_ok_then_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """API-03: a reachable DB reports ok; a failed probe degrades gracefully."""
    reachable = client.get("/api/v1/health")
    assert reachable.json()["database"] == "ok"
    assert reachable.json()["status"] == "ok"

    async def _not_ready(_self: Repository) -> bool:
        return False

    monkeypatch.setattr(Repository, "check_database_ready", _not_ready)
    degraded = client.get("/api/v1/health")

    assert degraded.status_code == 200
    assert degraded.json()["database"] == "unavailable"
    assert degraded.json()["status"] == "degraded"


def test_health_reports_the_configured_provider_name(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """API-03: gateway_provider is the configured provider name only."""
    monkeypatch.setattr(
        "src.api.routes.get_settings",
        lambda: Settings(gateway_provider="openrouter"),
    )

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["gateway_provider"] == "openrouter"
