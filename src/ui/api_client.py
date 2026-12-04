"""HTTP client wrapper for the local REST API.

This is the only module under ``src/ui`` that touches ``httpx``. It builds
requests, parses responses into the UI-local wire models, and raises a pt-BR
``ApiError`` on any failure so the Streamlit layer can show a plain message.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from src.ui.models import (
    EvaluationRequest,
    EvaluationResponse,
    HealthInfo,
    Line,
    TranscriptionResponse,
)

DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"
UNREACHABLE_MESSAGE = (
    "Não foi possível conectar ao servidor. Verifique se o aplicativo está em execução."
)
GENERIC_ERROR_MESSAGE = "Ocorreu um erro inesperado."

FilePayload = tuple[str, bytes, str]


class ApiError(Exception):
    """A user-facing error, carried in pt-BR."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _detail_from_response(response: httpx.Response) -> str | None:
    """Return the backend ``detail`` string when present, else ``None``."""
    try:
        payload = response.json()
    except ValueError:
        return None
    if isinstance(payload, dict):
        detail = payload.get("detail")
        if isinstance(detail, str):
            return detail
    return None


def filter_empty_lines(lines: list[Line]) -> list[Line]:
    """Drop lines whose ``texto`` is empty or whitespace-only, preserving order."""
    return [line for line in lines if line.texto.strip()]


class ApiClient:
    """Synchronous HTTP client for the loopback API."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 320.0,
    ) -> None:
        self.base_url = base_url or os.environ.get("API_BASE_URL") or DEFAULT_API_BASE_URL
        self._client = httpx.Client(
            base_url=self.base_url,
            transport=transport,
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """Send one request, mapping connection and status failures to ``ApiError``."""
        try:
            response = self._client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise ApiError(UNREACHABLE_MESSAGE) from exc
        if not response.is_success:
            detail = _detail_from_response(response)
            raise ApiError(detail if detail is not None else GENERIC_ERROR_MESSAGE)
        return response

    def health(self) -> HealthInfo:
        response = self._request("GET", "/health")
        return HealthInfo.from_dict(response.json())

    def transcribe(self, *, document_type: str, files: list[FilePayload]) -> TranscriptionResponse:
        response = self._request(
            "POST",
            "/transcribe",
            data={"document_type": document_type},
            files=[("files", (name, content, mime)) for name, content, mime in files],
        )
        return TranscriptionResponse.from_dict(response.json())

    def evaluate(self, request: EvaluationRequest) -> EvaluationResponse:
        response = self._request("POST", "/evaluate", json=request.to_dict())
        return EvaluationResponse.from_dict(response.json())
