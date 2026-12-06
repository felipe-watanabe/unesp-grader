#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the pt-BR correction report from Markdown to a deterministic PDF.

Usage:
    python gerar_pdf.py relatorio_correcao.md -o relatorio_correcao.pdf

The script consumes the Markdown report produced by the ``unesp-grader`` skill
Stage 4 and mirrors the PDF rules stated in ``SKILL.md``: a deterministic
creation date, 15 mm margins, a 9 pt LGPD note, and non-Latin-1 characters
degraded to ``?``.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from fpdf import FPDF
except ImportError:  # pragma: no cover - depends on the host environment
    raise SystemExit(
        "Erro: a dependência fpdf2 não está instalada. Execute 'uv sync' no projeto."
    ) from None

PAGE_MARGIN_MM = 15.0
PDF_CREATION_DATE = datetime(2000, 1, 1, tzinfo=timezone.utc)
DEFAULT_FONT = "Helvetica"

BODY_COLOR = (0, 0, 0)
HEADING_COLOR = (26, 26, 26)
LGPD_COLOR = (85, 85, 85)
QUOTE_COLOR = (51, 51, 51)

SAFE_GLYPH = "?"

# Fold common typographic punctuation to its ASCII/Latin-1 equivalent so the core
# font shows ordinary punctuation instead of ``?``.
_SMART_PUNCTUATION = {
    "\u2018": "'",  # left single quotation mark
    "\u2019": "'",  # right single quotation mark
    "\u201a": "'",  # single low-9 quotation mark
    "\u201b": "'",  # single high-reversed-9 quotation mark
    "\u201c": '"',  # left double quotation mark
    "\u201d": '"',  # right double quotation mark
    "\u201e": '"',  # double low-9 quotation mark
    "\u201f": '"',  # double high-reversed-9 quotation mark
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u2015": "-",  # horizontal bar
    "\u2026": "...",  # horizontal ellipsis
    "\u00a0": " ",  # no-break space
}

# Inline Markdown subset: an escaped literal, bold (``**text**``), or italic
# (``*text*``). Escaped characters are handled first so a literal ``\*`` is not
# mistaken for emphasis.
_INLINE_RE = re.compile(
    r"\\([\\`*_{}\[\]()#+\-.!|>~])"
    r"|\*\*(.+?)\*\*"
    r"|\*(?!\*)(.+?)(?<!\*)\*"
)

# A numbered step line: ``1. **Título** — 2,5 / 4,0``.
_STEP_RE = re.compile(r"^(\d+)\.\s+(.*)$")


def _safe_pdf_text(text: str) -> str:
    """Map typographic punctuation to ASCII and degrade other Unicode to ``?``."""
    safe_chars: list[str] = []
    for char in text:
        mapped = _SMART_PUNCTUATION.get(char)
        if mapped is not None:
            safe_chars.append(mapped)
            continue
        try:
            char.encode("latin-1")
        except UnicodeEncodeError:
            safe_chars.append(SAFE_GLYPH)
        else:
            safe_chars.append(char)
    return "".join(safe_chars)


def _parse_inline(text: str) -> list[tuple[str, str]]:
    """Split a Markdown line into ``(text, style)`` runs.

    ``style`` is an empty string for normal text, ``B`` for bold, or ``I`` for
    italic. Backslash escapes emitted by the Markdown renderer are resolved to
    their literal character.
    """
    runs: list[tuple[str, str]] = []
    cursor = 0
    for match in _INLINE_RE.finditer(text):
        if match.start() > cursor:
            runs.append((text[cursor : match.start()], ""))
        if match.group(1) is not None:
            runs.append((match.group(1), ""))
        elif match.group(2) is not None:
            runs.append((match.group(2), "B"))
        else:
            runs.append((match.group(3), "I"))
        cursor = match.end()
    if cursor < len(text):
        runs.append((text[cursor:], ""))
    return runs or [(text, "")]


def _line_height(size: float) -> float:
    """Return the line height in millimetres for a font size in points."""
    return size * 0.352778 * 1.35


def _write_block(
    pdf: FPDF,
    text: str,
    *,
    size: float = 10.5,
    base_style: str = "",
    color: tuple[int, int, int] = BODY_COLOR,
    indent: float = 0.0,
    hanging: float = 0.0,
    space_after: float = 2.0,
) -> None:
    """Write one inline-styled paragraph, wrapping at the right margin.

    ``indent`` shifts the whole block; ``hanging`` pushes continuation lines
    further right than the first line (used for numbered steps).
    """
    height = _line_height(size)
    left = PAGE_MARGIN_MM + indent
    previous_margin = pdf.l_margin

    pdf.set_left_margin(left + hanging)
    pdf.set_text_color(*color)
    pdf.set_x(left)
    for fragment, style in _parse_inline(text):
        safe = _safe_pdf_text(fragment)
        if not safe:
            continue
        pdf.set_font(DEFAULT_FONT, style or base_style, size)
        pdf.write(height, safe)
    pdf.set_left_margin(previous_margin)
    pdf.ln(height + space_after)


def _write_heading(
    pdf: FPDF,
    text: str,
    *,
    size: float,
    space_before: float,
    space_after: float,
) -> None:
    """Write a bold heading with the given surrounding space."""
    if space_before:
        pdf.ln(space_before)
    _write_block(
        pdf,
        text,
        size=size,
        base_style="B",
        color=HEADING_COLOR,
        space_after=space_after,
    )


def _render_blockquote(pdf: FPDF, lines: list[str]) -> None:
    """Render a ``>`` block, using the small gray LGPD style when applicable."""
    parts: list[str] = []
    for raw in lines:
        content = raw.lstrip()[1:]
        if content.startswith(" "):
            content = content[1:]
        parts.append(content.strip())
    text = " ".join(part for part in parts if part)
    if not text:
        return
    if "Aviso LGPD:" in text:
        _write_block(
            pdf,
            text,
            size=9.0,
            base_style="I",
            color=LGPD_COLOR,
            indent=3.0,
            space_after=2.0,
        )
    else:
        _write_block(
            pdf,
            text,
            size=10.0,
            base_style="I",
            color=QUOTE_COLOR,
            indent=3.0,
            space_after=2.0,
        )


def _render_markdown(pdf: FPDF, markdown: str) -> None:
    """Render the report Markdown subset onto the PDF document."""
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        if stripped.startswith("### "):
            _write_heading(
                pdf,
                stripped[4:].strip(),
                size=12.0,
                space_before=2.5,
                space_after=1.5,
            )
            index += 1
            continue

        if stripped.startswith("## "):
            _write_heading(
                pdf,
                stripped[3:].strip(),
                size=13.5,
                space_before=3.5,
                space_after=2.0,
            )
            index += 1
            continue

        if stripped.startswith("# "):
            _write_heading(
                pdf,
                stripped[2:].strip(),
                size=18.0,
                space_before=0.0,
                space_after=3.0,
            )
            index += 1
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                quote_lines.append(lines[index])
                index += 1
            _render_blockquote(pdf, quote_lines)
            continue

        step = _STEP_RE.match(stripped)
        if step is not None:
            _write_block(
                pdf,
                f"{step.group(1)}. {step.group(2)}",
                hanging=6.0,
                space_after=1.0,
            )
            index += 1
            # Continuation lines are indented by three spaces in the report.
            while index < len(lines) and lines[index].startswith("   ") and lines[index].strip():
                _write_block(pdf, lines[index].strip(), indent=6.0, space_after=1.0)
                index += 1
            continue

        if stripped.startswith("Aviso LGPD:"):
            _write_block(
                pdf,
                stripped,
                size=9.0,
                base_style="I",
                color=LGPD_COLOR,
                indent=3.0,
                space_after=2.0,
            )
            index += 1
            continue

        indent = 6.0 if line.startswith("   ") else 0.0
        _write_block(pdf, stripped, indent=indent)
        index += 1


def build(markdown: str, output: Path) -> None:
    """Render ``markdown`` and write the resulting PDF to ``output``."""
    pdf = FPDF()
    pdf.set_creation_date(PDF_CREATION_DATE)
    pdf.set_margins(PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM)
    pdf.set_auto_page_break(auto=True, margin=PAGE_MARGIN_MM)
    pdf.set_title("Relatório de Correção")
    pdf.set_author("unesp-grader")
    pdf.set_creator("unesp-grader")
    pdf.set_subject("Correção de questão discursiva UNESP 2ª fase")
    pdf.add_page()

    _render_markdown(pdf, markdown)

    output.write_bytes(bytes(pdf.output()))


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and render the PDF report."""
    parser = argparse.ArgumentParser(
        description="Gera o PDF do relatório de correção a partir do Markdown.",
    )
    parser.add_argument(
        "markdown",
        help="Caminho do relatório de correção em Markdown.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Caminho do PDF de saída (padrão: o mesmo do Markdown com extensão .pdf).",
    )
    args = parser.parse_args(argv)

    markdown_path = Path(args.markdown)
    if not markdown_path.is_file():
        print(f"Erro: arquivo Markdown não encontrado: {markdown_path}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else markdown_path.with_suffix(".pdf")

    try:
        markdown = markdown_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Erro: não foi possível ler {markdown_path}: {exc}", file=sys.stderr)
        return 1

    try:
        build(markdown, output_path)
    except OSError as exc:
        print(f"Erro: não foi possível gravar {output_path}: {exc}", file=sys.stderr)
        return 1

    print(f"PDF gerado: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
