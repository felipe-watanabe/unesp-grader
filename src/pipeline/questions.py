"""Deterministic question detection and section matching for transcribed documents.

Stage 1 produces a plain transcription; this module turns a transcribed statement
into labeled questions and matches response/answer-key sections back to them by
their enumeration label.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from src.pipeline.transcriber import Transcription, TranscriptionLine

# Order matters: an alphanumeric label (``1a``) also starts with digits, so it
# must be checked before the numeric pattern. Alphabetic labels are lowercase and
# roman labels are uppercase, so those two never overlap.
_ENUMERATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\d+[a-z][.)]?(?=\s|$)"),  # alphanumeric: 1a, 1b, 1a., 1b)
    re.compile(r"^\d+[.)]"),  # numeric: 1., 2., 1), 2)
    re.compile(r"^[a-z][.)]"),  # alphabetic: a), b), a., b.
    re.compile(r"^[IVXLCDM]+[.]"),  # roman: I., II.
)

# A top-level question header such as ``Questão 1`` / ``QUESTÃO 02`` / ``Resolução 3``.
_QUESTION_HEADER_RE = re.compile(
    r"^(?:quest[a-zãõ]+|resolu[cç][a-zãõ]+)\s*[.:\-–—]?\s*(\d+)\b",
    re.IGNORECASE,
)

# The answer boundary on a Vunesp answer sheet: the printed question ends and the
# student's answer begins (``RASCUNHO`` / ``RESOLUÇÃO E RESPOSTA``). The printed
# rule is often framed by dashes (``— RESOLUÇÃO E RESPOSTA —``), so leading
# separator punctuation is ignored before the keyword.
_ANSWER_BOUNDARY_RE = re.compile(
    r"^[\s\-–—−‒•·]*\s*(?:rascunho|resolu[cç][aã]o\s+e\s+respostas?)\b",
    re.IGNORECASE,
)


def _normalize_number(number: str) -> str:
    """Strip leading zeros from a question number (``01`` → ``1``, ``0`` → ``0``)."""
    return number.lstrip("0") or "0"


def _parent_label(label: str) -> str:
    """Return the parent question label (``1a`` → ``1``, ``I`` → ``I``)."""
    return re.sub(r"[a-z]+$", "", label)


class Question(BaseModel):
    """One detected question with its enumeration label and verbatim text.

    ``texto`` is the specific sub-question text (``a)``, ``b)``, …); ``enunciado``
    is the shared statement that precedes the sub-questions — the source text and
    bibliographic reference — reproduced verbatim in the report.
    """

    label: str
    texto: str
    enunciado: str = ""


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


def parse_question_header(texto: str) -> str | None:
    """Return the number of a top-level question header (``Questão 1``/``Resolução 3``).

    Recognizes ``Questão N``/``Questao N`` and ``Resolução N``/``Resolucao N``,
    with an optional ``.``/``:``/``-`` separator and any casing. Leading zeros are
    stripped (``Questão 01`` → ``1``). Returns ``None`` when the line does not
    begin with a question header.
    """
    candidate = texto.lstrip()
    match = _QUESTION_HEADER_RE.match(candidate)
    if match is not None:
        return _normalize_number(match.group(1))
    return None


def _match_enumeration(texto: str) -> tuple[str, str] | None:
    """Classify a leading enumeration as ``(kind, label)``.

    ``kind`` is ``"boundary"`` (``RASCUNHO``/``RESOLUÇÃO E RESPOSTA``),
    ``"question"`` (a literal ``Questão N``/``Resolução N`` header), ``"numeric"``
    (a bare ``N.``/``N)``), ``"alphanum"`` (``1a``), ``"alpha"`` (``a``), or
    ``"roman"`` (``I``). Returns ``None`` for a line that does not begin with a
    recognized enumeration.
    """
    candidate = texto.lstrip()

    if _ANSWER_BOUNDARY_RE.match(candidate):
        return ("boundary", "")

    header = parse_question_header(candidate)
    if header is not None:
        return ("question", header)

    for kind, pattern in (
        ("alphanum", _ENUMERATION_PATTERNS[0]),
        ("numeric", _ENUMERATION_PATTERNS[1]),
        ("alpha", _ENUMERATION_PATTERNS[2]),
        ("roman", _ENUMERATION_PATTERNS[3]),
    ):
        match = pattern.match(candidate)
        if match is not None:
            label = match.group(0).rstrip(".)")
            if kind == "numeric":
                label = _normalize_number(label)
            return (kind, label)

    return None


def _split_sections(
    lines: list[TranscriptionLine],
    *,
    prepend_preamble: bool,
    stop_at_boundary: bool,
) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Split enumerated lines into ``(label, text)`` sections, resolving hierarchy.

    A literal header (``Questão N``/``Resolução N``) followed by alphabetic items
    (``a``, ``b``, …) becomes their parent: the items are labeled ``Na``, ``Nb``, …
    and the header line, its preamble, and any numbered/roman/alphanumeric content
    in the body are dropped from the item text — but the preamble (source text and
    bibliographic reference) is preserved as the parent's ``enunciado`` (returned in
    the second value). A literal header not followed by items is its own section. A
    bare numeric header (``N.``/``N)``) also parents its alphabetic items, but a
    following header ends it as a leaf. Outside a literal header, alphanumeric
    (``1a``) and roman (``I.``) labels are self-contained items.

    An answer boundary (``RASCUNHO``/``RESOLUÇÃO E RESPOSTA``) separates the printed
    question from the student's answer. When ``stop_at_boundary`` is set, the split
    stops there (used to detect questions from the printed statement); otherwise the
    boundary discards the printed sections already accumulated while keeping the
    header prefix, so the answer items still inherit the question number (used to
    match answer sections).

    Returns ``(sections, enunciados)``: ``sections`` is the ordered ``(label, text)``
    list, and ``enunciados`` maps each parent label to its shared statement text.
    """
    sections: list[tuple[str, str]] = []
    enunciados: dict[str, str] = {}
    prefix: str | None = None
    pending_header: str | None = None
    in_literal_question: bool = False
    header_lines: list[str] = []
    current_label: str | None = None
    current_lines: list[str] = []
    pre_lines: list[str] = []

    def flush_item() -> None:
        nonlocal current_label, current_lines
        if current_label is not None:
            sections.append((current_label, "\n".join(current_lines)))
            current_label = None
            current_lines = []

    def flush_header_as_leaf() -> None:
        nonlocal pending_header, header_lines
        if pending_header is not None:
            sections.append((pending_header, "\n".join(header_lines)))
            pending_header = None
            header_lines = []

    for line in lines:
        text = line.texto
        classified = _match_enumeration(text)
        if classified is None:
            if current_label is not None:
                current_lines.append(text)
            elif pending_header is not None:
                header_lines.append(text)
            else:
                pre_lines.append(text)
            continue

        kind, label = classified
        if kind == "boundary":
            flush_item()
            flush_header_as_leaf()
            in_literal_question = False
            if stop_at_boundary:
                break
            # Discard the printed question items accumulated before the boundary
            # so only the student's answer sections remain. Keep ``prefix`` so the
            # answer's ``a)`` still inherits the question number.
            sections.clear()
            enunciados.clear()
            continue

        if kind == "question":
            flush_item()
            flush_header_as_leaf()
            pending_header = label
            in_literal_question = True
            header_lines = [text]
            prefix = None
            continue

        if kind == "numeric":
            if in_literal_question:
                # A bare number inside a literal question's body is quoted content.
                if current_label is not None:
                    current_lines.append(text)
                else:
                    header_lines.append(text)
                continue
            flush_item()
            flush_header_as_leaf()
            pending_header = label
            header_lines = [text]
            prefix = None
            continue

        # Leaf item: alphabetic, alphanumeric, or roman.
        if in_literal_question:
            if kind == "alpha":
                # A sub-item of the current literal question.
                if pending_header is not None:
                    prefix = pending_header
                    pending_header = None
                    enunciados[prefix] = "\n".join(header_lines[1:]).strip()
                    header_lines = []
            else:
                # Alphanumeric/roman inside a literal question's body is content.
                if current_label is not None:
                    current_lines.append(text)
                else:
                    header_lines.append(text)
                continue
        elif pending_header is not None:
            if kind == "alpha":
                prefix = pending_header
                pending_header = None
                enunciados[prefix] = "\n".join(header_lines).strip()
                header_lines = []
            else:
                flush_header_as_leaf()
                prefix = None
        flush_item()
        if kind == "alpha" and prefix is not None:
            current_label = f"{prefix}{label}"
        else:
            current_label = label
        current_lines = [text]

    flush_item()
    flush_header_as_leaf()

    if prepend_preamble and pre_lines and sections:
        first_label, first_text = sections[0]
        sections[0] = (first_label, "\n".join([*pre_lines, first_text]))

    return sections, enunciados


def detect_questions(transcription: Transcription) -> list[Question]:
    """Split a transcribed statement into questions by their enumeration.

    A line beginning with a recognized enumeration starts a new question; every
    following non-enumeration line is appended to that question's ``texto``. A
    top-level header (``Questão N`` or ``N.``) followed by alphabetic sub-items
    (``a``, ``b``, …) makes each sub-item its own question, labeled ``Na``, ``Nb``,
    …. Lines before the first enumeration are prepended to the first question. A
    statement with no recognized enumeration yields one unlabeled question
    (``label == ""``) containing the whole joined text, and an empty transcription
    yields ``[]``.
    """
    sections, enunciados = _split_sections(
        transcription.linhas, prepend_preamble=True, stop_at_boundary=True
    )
    if sections:
        return [
            Question(
                label=label,
                texto=text,
                enunciado=enunciados.get(_parent_label(label), ""),
            )
            for label, text in sections
        ]

    text = "\n".join(line.texto for line in transcription.linhas)
    if transcription.linhas:
        return [Question(label="", texto=text)]
    return []


def detect_questions_from_text(text: str) -> list[Question]:
    """Detect questions in a raw typed statement, splitting it into lines first.

    Whitespace-only lines are dropped so blank or whitespace-only input yields no
    questions. The synthetic transcription mirrors the OCR shape and delegates to
    :func:`detect_questions` unchanged.
    """
    textos = [line for line in text.splitlines() if line.strip()]
    linhas = [
        TranscriptionLine(numero=index, texto=texto) for index, texto in enumerate(textos, start=1)
    ]
    return detect_questions(Transcription(linhas=linhas, total_linhas_validas=len(linhas)))


def match_sections(
    transcription: Transcription,
    questions: list[Question],
) -> dict[str, str]:
    """Map each question label to its matching answer section.

    A line beginning with one of the questions' labels starts a section; the
    following lines are grouped into it until the next matching label. The section
    text includes the label line plus its body. Questions with no matching section
    are absent, and labels may appear in any order. Alphabetic sub-items under a
    top-level header are matched to their combined labels (``Na``).
    """
    labels = {question.label for question in questions if question.label}
    sections, _ = _split_sections(
        transcription.linhas, prepend_preamble=False, stop_at_boundary=False
    )
    return {label: text for label, text in sections if label in labels}
