"""The versioned API router and its endpoint handlers."""

from __future__ import annotations

from fastapi import APIRouter, Request

from src.api.schemas import HealthResponse
from src.core.config import get_settings
from src.core.secrets import keyring_backend_status
from src.db.repository import Repository
from src.gateway.client import GatewayClient

router = APIRouter(prefix="/api/v1")


async def _get_repository(request: Request) -> Repository:
    """Return the app's lazy ``Repository``, connecting it on first use."""
    repository: Repository | None = getattr(request.app.state, "repository", None)
    if repository is None:
        db_path = getattr(request.app.state, "db_path", None)
        repository = Repository(db_path)
        await repository.connect()
        request.app.state.repository = repository
    return repository


async def _get_gateway_client(request: Request) -> GatewayClient:
    """Return the injected gateway client, building a lazy per-app one if absent."""
    client: GatewayClient | None = getattr(request.app.state, "gateway_client", None)
    if client is None:
        client = GatewayClient(getattr(request.app.state, "settings", None))
        request.app.state.gateway_client = client
    return client


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Report service health without ever exposing a raw credential."""
    database = "unavailable"
    try:
        repository = await _get_repository(request)
        if await repository.check_database_ready():
            database = "ok"
    except Exception:
        database = "unavailable"

    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        gateway_provider=get_settings().gateway_provider,
        keyring_backend=keyring_backend_status(),
        database=database,
    )
