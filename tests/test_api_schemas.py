"""Unit tests for the REST API request/response schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.api import schemas
from src.api.schemas import ErrorResponse, HealthResponse


def test_health_response_exposes_its_four_fields() -> None:
    """API-03: health carries status, provider, keyring backend, and DB status."""
    response = HealthResponse(
        status="ok",
        gateway_provider="deepseek",
        keyring_backend="keyring",
        database="ok",
    )

    assert response.status == "ok"
    assert response.gateway_provider == "deepseek"
    assert response.keyring_backend == "keyring"
    assert response.database == "ok"


def test_health_response_round_trips_json_and_rejects_unknown_status() -> None:
    """API-03: the health shape round-trips; only ok/degraded are valid statuses."""
    response = HealthResponse.model_validate_json(
        '{"status": "degraded", "gateway_provider": "openrouter", '
        '"keyring_backend": "env", "database": "unavailable"}'
    )

    assert response.status == "degraded"
    assert response.gateway_provider == "openrouter"
    assert response.keyring_backend == "env"
    assert response.database == "unavailable"

    with pytest.raises(ValidationError):
        HealthResponse.model_validate(
            {
                "status": "down",
                "gateway_provider": "openrouter",
                "keyring_backend": "env",
                "database": "unavailable",
            }
        )


def test_error_response_round_trips_a_portuguese_detail() -> None:
    """API-03: errors carry a pt-BR detail through a JSON round-trip."""
    response = ErrorResponse.model_validate_json('{"detail": "Registro não encontrado."}')

    assert response.detail == "Registro não encontrado."
    assert response.model_dump() == {"detail": "Registro não encontrado."}


def test_schemas_module_imports_cleanly() -> None:
    """API-03: the schemas module exposes the health and error models."""
    assert schemas.HealthResponse is HealthResponse
    assert schemas.ErrorResponse is ErrorResponse
