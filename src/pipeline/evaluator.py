"""Pedagogical evaluation of confirmed questions against an answer key.

Stage 2 of the grading pipeline. The models defined here are the data contract
shared by the evaluator, the gateway call, and downstream reporting.
"""

from __future__ import annotations

from enum import Enum
from typing import Self

from pydantic import BaseModel, Field, model_validator


class KeySource(str, Enum):  # noqa: UP042 - design fixes the str-Enum contract
    """Where the correct answer used for grading came from."""

    UPLOADED = "uploaded"
    AI_DERIVED = "ai_derived"


class EnunciadoSource(str, Enum):  # noqa: UP042 - design fixes the str-Enum contract
    """How the question statement (enunciado) was provided."""

    TEXT = "text"
    FILE = "file"


class EnunciadoInput(BaseModel):
    """The question statement, as typed text or as uploaded page images."""

    source: EnunciadoSource
    text: str | None = None
    image_data_urls: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_source_payload(self) -> Self:
        if self.source is EnunciadoSource.TEXT and not (self.text or "").strip():
            raise ValueError("O enunciado em texto não pode estar vazio.")
        if self.source is EnunciadoSource.FILE and not self.image_data_urls:
            raise ValueError("O enunciado em arquivo exige ao menos uma imagem.")
        return self


class QuestionInput(BaseModel):
    """One confirmed question to grade against its matched sections."""

    label: str
    statement: str
    response_section: str
    answer_key_section: str | None = None
    max_score: float

    @model_validator(mode="after")
    def _validate_max_score(self) -> Self:
        if self.max_score <= 0:
            raise ValueError("A pontuação máxima da questão deve ser maior que zero.")
        return self


class StepFeedback(BaseModel):
    """One grading step with its maximum and awarded points."""

    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str


class QuestionGradingResponse(BaseModel):
    """The model's graded response for one question."""

    steps: list[StepFeedback]
    feedback: str
    derived_answer: str | None = None


class QuestionResult(BaseModel):
    """The caller-facing result for one graded question."""

    label: str
    key_source: KeySource
    derived_answer: str | None = None
    score: float
    max_score: float
    steps: list[StepFeedback]
    feedback: str


class EvaluationResult(BaseModel):
    """The per-question results plus the evaluation totals."""

    questions: list[QuestionResult]
    total_score: float
    total_max_score: float
