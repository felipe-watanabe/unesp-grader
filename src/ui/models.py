"""UI-local wire-mirror dataclasses for the REST API contract.

These dataclasses mirror the backend JSON field-for-field so that ``src/ui``
stays self-contained (no backend imports). Response models expose a strict
``from_dict`` constructor; shared and request models also expose ``to_dict``.

The pt-BR identifiers (``linhas``, ``numero``, ``texto``, ``total_linhas_validas``,
``observacoes_visuais``) are the wire-contract names fixed by the backend and are
intentionally kept 1:1. Every other identifier is English.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

UPLOADED = "uploaded"
AI_DERIVED = "ai_derived"


# ---------- response-only (from_dict) ----------
@dataclass(frozen=True)
class HealthInfo:
    status: str
    gateway_provider: str
    keyring_backend: str
    database: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HealthInfo:
        return cls(
            status=data["status"],
            gateway_provider=data["gateway_provider"],
            keyring_backend=data["keyring_backend"],
            database=data["database"],
        )


@dataclass(frozen=True)
class DetectedQuestion:
    label: str
    texto: str
    enunciado: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DetectedQuestion:
        return cls(
            label=data["label"],
            texto=data["texto"],
            enunciado=data.get("enunciado", ""),
        )


@dataclass(frozen=True)
class TranscriptionResponse:
    document_id: int
    document_type: str
    transcription: Transcription
    questions: list[DetectedQuestion] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranscriptionResponse:
        questions_data = data.get("questions")
        questions = (
            None
            if questions_data is None
            else [DetectedQuestion.from_dict(item) for item in questions_data]
        )
        return cls(
            document_id=data["document_id"],
            document_type=data["document_type"],
            transcription=Transcription.from_dict(data["transcription"]),
            questions=questions,
        )


@dataclass(frozen=True)
class Step:
    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Step:
        return cls(
            step=data["step"],
            title=data["title"],
            maximum_points=data["maximum_points"],
            awarded_points=data["awarded_points"],
            rationale=data["rationale"],
        )


@dataclass(frozen=True)
class Feedback:
    strengths: str
    gaps: str
    study_guidance: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Feedback:
        return cls(
            strengths=data.get("strengths", ""),
            gaps=data.get("gaps", ""),
            study_guidance=data.get("study_guidance", ""),
        )


@dataclass(frozen=True, kw_only=True)
class QuestionResult:
    label: str
    key_source: str
    derived_answer: str | None = None
    score: float
    max_score: float
    steps: list[Step]
    feedback: Feedback

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QuestionResult:
        return cls(
            label=data["label"],
            key_source=data["key_source"],
            derived_answer=data.get("derived_answer"),
            score=data["score"],
            max_score=data["max_score"],
            steps=[Step.from_dict(item) for item in data["steps"]],
            feedback=Feedback.from_dict(data["feedback"]),
        )


@dataclass(frozen=True)
class EvaluationResult:
    questions: list[QuestionResult]
    total_score: float
    total_max_score: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvaluationResult:
        return cls(
            questions=[QuestionResult.from_dict(item) for item in data["questions"]],
            total_score=data["total_score"],
            total_max_score=data["total_max_score"],
        )


@dataclass(frozen=True)
class EvaluationResponse:
    record_id: int
    result: EvaluationResult

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvaluationResponse:
        return cls(
            record_id=data["record_id"],
            result=EvaluationResult.from_dict(data["result"]),
        )


@dataclass(frozen=True)
class FileReference:
    position: int
    original_filename: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FileReference:
        return cls(
            position=data["position"],
            original_filename=data["original_filename"],
        )


@dataclass(frozen=True)
class DocumentReference:
    id: int
    kind: str
    files: list[FileReference]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DocumentReference:
        return cls(
            id=data["id"],
            kind=data["kind"],
            files=[FileReference.from_dict(item) for item in data["files"]],
        )


@dataclass(frozen=True)
class HistoryItem:
    id: int
    created_at: str
    total_score: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoryItem:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            total_score=data["total_score"],
        )


@dataclass(frozen=True)
class HistoryQuestion:
    label: str
    text: str
    response_section: str
    answer_key_section: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoryQuestion:
        return cls(
            label=data["label"],
            text=data["text"],
            response_section=data["response_section"],
            answer_key_section=data["answer_key_section"],
        )


@dataclass(frozen=True)
class HistoryRecord:
    id: int
    created_at: str
    response_document: DocumentReference | None
    statement_document: DocumentReference | None
    answer_key_document: DocumentReference | None
    questions: list[HistoryQuestion]
    results: list[QuestionResult]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoryRecord:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            response_document=_document_or_none(data["response_document"]),
            statement_document=_document_or_none(data["statement_document"]),
            answer_key_document=_document_or_none(data["answer_key_document"]),
            questions=[HistoryQuestion.from_dict(item) for item in data["questions"]],
            results=[QuestionResult.from_dict(item) for item in data["results"]],
        )


# ---------- shared (from_dict + to_dict) ----------
@dataclass(frozen=True)
class Line:
    numero: int
    texto: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Line:
        return cls(numero=data["numero"], texto=data["texto"])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Transcription:
    linhas: list[Line]
    total_linhas_validas: int
    observacoes_visuais: list[str]
    caixa_isolada: bool | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transcription:
        return cls(
            linhas=[Line.from_dict(item) for item in data["linhas"]],
            total_linhas_validas=data["total_linhas_validas"],
            observacoes_visuais=list(data["observacoes_visuais"]),
            caixa_isolada=data.get("caixa_isolada"),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------- request-only (to_dict) ----------
@dataclass(frozen=True)
class ConfirmedQuestion:
    label: str
    statement: str
    max_score: float
    enunciado: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvaluationRequest:
    response_document_id: int
    statement_document_id: int | None
    answer_key_document_id: int | None
    response_transcription: Transcription
    answer_key_transcription: Transcription | None
    questions: list[ConfirmedQuestion]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------- local (no dict methods) ----------
@dataclass(frozen=True)
class Export:
    content: bytes
    media_type: str
    filename: str


def _document_or_none(value: dict[str, Any] | None) -> DocumentReference | None:
    if value is None:
        return None
    return DocumentReference.from_dict(value)
