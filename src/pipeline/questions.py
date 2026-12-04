"""Deterministic question detection and section matching for transcribed documents.

Stage 1 produces a plain transcription; this module turns a transcribed statement
into labeled questions and matches response/answer-key sections back to them by
their enumeration label.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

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
