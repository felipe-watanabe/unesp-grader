"""Integration tests for the app factory: CORS, body limit, OpenAPI, handlers."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.gateway.errors import GatewayConfigError, GatewayTransientError

pytestmark = pytest.mark.integration


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    """Build the API app against a throwaway database path."""
    return create_app(db_path=tmp_path / "api.db")


def _preflight(client: TestClient, origin: str):
    """Send a CORS preflight request from ``origin``."""
    return client.options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_external_origin_is_denied(app: FastAPI) -> None:
    """API-02: an origin outside the allowlist gets no CORS grant."""
    response = _preflight(TestClient(app), "http://evil.example.com")
    assert "access-control-allow-origin" not in response.headers


def test_loopback_ip_origin_is_allowed(app: FastAPI) -> None:
    """API-02: the loopback UI origin is allowed."""
    origin = "http://127.0.0.1:8501"
    response = _preflight(TestClient(app), origin)
    assert response.headers.get("access-control-allow-origin") == origin


def test_localhost_origin_is_allowed(app: FastAPI) -> None:
    """API-02: the localhost UI origin is allowed."""
    origin = "http://localhost:8501"
    response = _preflight(TestClient(app), origin)
    assert response.headers.get("access-control-allow-origin") == origin


def test_oversized_body_is_rejected_with_413(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """API-04: a body above the cap is rejected with a pt-BR 413 detail."""
    monkeypatch.setattr("src.api.main.MAX_BODY_BYTES", 32)

    @app.post("/_test/echo")
    async def _echo() -> dict[str, str]:
        return {"ok": "yes"}

    response = TestClient(app).post("/_test/echo", content=b"x" * 100)

    assert response.status_code == 413
    assert response.json() == {"detail": "Arquivo muito grande."}


def test_openapi_is_served_and_lists_health(app: FastAPI) -> None:
    """API-03: the OpenAPI document is served and documents the health route."""
    response = TestClient(app).get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_gateway_transient_error_maps_to_502(app: FastAPI) -> None:
    """Gateway failures exhaust retries into a pt-BR 502 response."""
    @app.get("/_test/transient")
    async def _transient() -> None:
        raise GatewayTransientError(503)

    response = TestClient(app).get("/_test/transient")

    assert response.status_code == 502
    assert response.json() == {"detail": "Falha temporária no serviço de IA."}


def test_config_error_maps_to_500_without_leaking_details(app: FastAPI) -> None:
    """Missing server configuration maps to a pt-BR 500 with no internals."""
    @app.get("/_test/config")
    async def _config() -> None:
        raise GatewayConfigError("GATEWAY_PROVIDER ausente")

    response = TestClient(app).get("/_test/config")

    assert response.status_code == 500
    assert response.json() == {"detail": "Configuração inválida no servidor."}
    assert "GATEWAY_PROVIDER" not in response.text
