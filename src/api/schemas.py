"""Pydantic v2 request/response contracts for the REST API."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, model_validator

from src.pipeline.evaluator import EvaluationResult, QuestionResult
from src.pipeline.questions import Question
from src.pipeline.transcriber import Transcription


class HealthResponse(BaseModel):
    """Service health, masked provider, keyring backend, DB status, and version."""

    status: Literal["ok", "degraded"]
    gateway_provider: str
    keyring_backend: str
    database: str
    version: str


class ErrorResponse(BaseModel):
    """A user-facing error payload with a pt-BR ``detail`` message."""

    detail: str


class TranscriptionResponse(BaseModel):
    """A transcribed document, plus its detected questions when it is a statement."""

    document_id: int
    document_type: Literal["response", "statement", "answer_key"]
    transcription: Transcription
    questions: list[Question] | None = None


class DetectQuestionsRequest(BaseModel):
    """The raw typed statement text whose questions are to be detected."""

    text: str


class ConfirmedQuestion(BaseModel):
    """One confirmed question with its label, statement text, and maximum score."""

    label: str
    statement: str
    max_score: float
    enunciado: str = ""

    @model_validator(mode="after")
    def _validate_max_score(self) -> Self:
        if self.max_score <= 0:
            raise ValueError("A pontuação máxima da questão deve ser maior que zero.")
        return self


class EvaluationRequest(BaseModel):
    """The per-question evaluation request: document refs, transcriptions, questions."""

    response_document_id: int
    statement_document_id: int | None = None
    answer_key_document_id: int | None = None
    response_transcription: Transcription
    answer_key_transcription: Transcription | None = None
    questions: list[ConfirmedQuestion]

    @model_validator(mode="after")
    def _validate_questions(self) -> Self:
        if not self.questions:
            raise ValueError("Informe ao menos uma questão para a correção.")
        return self


class EvaluationResponse(BaseModel):
    """The evaluate response: the persisted record id and its per-question result."""

    record_id: int
    result: EvaluationResult


class FileReference(BaseModel):
    """One stored file of a document, in upload order."""

    position: int
    original_filename: str


class DocumentReference(BaseModel):
    """A document reference with its id, kind, and ordered file names."""

    id: int
    kind: str
    files: list[FileReference]


class HistoryItem(BaseModel):
    """One grading-session summary in the history list."""

    id: int
    created_at: str
    total_score: float


class HistoryQuestion(BaseModel):
    """One question of a history record with its matched sections."""

    label: str
    text: str
    response_section: str
    answer_key_section: str | None


class HistoryRecord(BaseModel):
    """A full grading session with document refs, matched questions, and results."""

    id: int
    created_at: str
    response_document: DocumentReference | None
    statement_document: DocumentReference | None
    answer_key_document: DocumentReference | None
    questions: list[HistoryQuestion]
    results: list[QuestionResult]
