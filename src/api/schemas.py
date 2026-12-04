"""Pydantic v2 request/response contracts for the REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from src.pipeline.questions import Question
from src.pipeline.transcriber import Transcription


class HealthResponse(BaseModel):
    """Service health, masked gateway provider, keyring backend, and DB status."""

    status: Literal["ok", "degraded"]
    gateway_provider: str
    keyring_backend: str
    database: str


class ErrorResponse(BaseModel):
    """A user-facing error payload with a pt-BR ``detail`` message."""

    detail: str


class TranscriptionResponse(BaseModel):
    """A transcribed document, plus its detected questions when it is a statement."""

    document_id: int
    document_type: Literal["response", "statement", "answer_key"]
    transcription: Transcription
    questions: list[Question] | None = None
