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
