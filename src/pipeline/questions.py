"""Deterministic question detection and section matching for transcribed documents.

Stage 1 produces a plain transcription; this module turns a transcribed statement
into labeled questions and matches response/answer-key sections back to them by
their enumeration label.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from src.pipeline.transcriber import Transcription

# Order matters: an alphanumeric label (``1a``) also starts with digits, so it
# must be checked before the numeric pattern. Alphabetic labels are lowercase and
# roman labels are uppercase, so those two never overlap.
_ENUMERATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\d+[a-z][.)]?(?=\s|$)"),  # alphanumeric: 1a, 1b, 1a., 1b)
    re.compile(r"^\d+[.)]"),  # numeric: 1., 2., 1), 2)
    re.compile(r"^[a-z][.)]"),  # alphabetic: a), b), a., b.
    re.compile(r"^[IVXLCDM]+[.]"),  # roman: I., II.
)


class Question(BaseModel):
    """One detected question with its enumeration label and verbatim text."""

    label: str
    texto: str


def parse_enumeration(texto: str) -> str | None:
    """Return the normalized question label at the start of ``texto``.

    Recognizes numeric (``1.``/``1)``), alphanumeric (``1a``/``1b``), alphabetic
    (``a)``/``a.``), and roman (``I.``/``II.``) enumerations. The label is the
    matched enumeration with any trailing ``.`` or ``)`` stripped. Returns
    ``None`` when the line does not begin with a recognized enumeration.
    """
    candidate = texto.lstrip()
    for pattern in _ENUMERATION_PATTERNS:
        match = pattern.match(candidate)
        if match is not None:
            return match.group(0).rstrip(".)")
    return None


def detect_questions(transcription: Transcription) -> list[Question]:
    """Split a transcribed statement into questions by their enumeration.

    A line beginning with a recognized enumeration starts a new question; every
    following non-enumeration line is appended to that question's ``texto``. Lines
    before the first enumeration are prepended to the first question. A statement
    with no recognized enumeration yields one unlabeled question (``label == ""``)
    containing the whole joined text, and an empty transcription yields ``[]``.
    """
    questions: list[Question] = []
    current_label = ""
    current_lines: list[str] = []
    started = False

    for line in transcription.linhas:
        label = parse_enumeration(line.texto)
        if label is not None:
            if started:
                questions.append(
                    Question(label=current_label, texto="\n".join(current_lines))
                )
                current_lines = [line.texto]
            else:
                started = True
                current_lines.append(line.texto)
            current_label = label
        else:
            current_lines.append(line.texto)

    if started:
        questions.append(Question(label=current_label, texto="\n".join(current_lines)))
    elif current_lines:
        questions.append(Question(label="", texto="\n".join(current_lines)))

    return questions


def match_sections(
    transcription: Transcription,
    questions: list[Question],
) -> dict[str, str]:
    """Map each question label to its matching answer section.

    A line beginning with one of the questions' labels starts a section; the
    following lines are grouped into it until the next matching label. The section
    text includes the label line plus its body. Questions with no matching section
    are absent, and labels may appear in any order.
    """
    labels = {question.label for question in questions if question.label}
    sections: dict[str, str] = {}
    current_label: str | None = None
    current_lines: list[str] = []

    for line in transcription.linhas:
        label = parse_enumeration(line.texto)
        if label is not None and label in labels:
            if current_label is not None:
                sections[current_label] = "\n".join(current_lines)
            current_label = label
            current_lines = [line.texto]
        elif current_label is not None:
            current_lines.append(line.texto)

    if current_label is not None:
        sections[current_label] = "\n".join(current_lines)

    return sections
