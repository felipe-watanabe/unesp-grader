"""Diplomatic, verbatim transcription of exam answer sheets.

Stage 1 of the grading pipeline. The models defined here are the data contract
shared by the transcriber, the gateway call, and downstream grading.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class TranscriptionLine(BaseModel):
    """One physical line of a transcribed document."""

    numero: int
    texto: str


class Transcription(BaseModel):
    """A full document transcription returned by the OCR model."""

    linhas: list[TranscriptionLine]
    total_linhas_validas: int
    observacoes_visuais: list[str] = Field(default_factory=list)
