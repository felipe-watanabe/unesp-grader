"""Unit tests for the pt-BR report constants, content builder, and renderers."""

from __future__ import annotations

from src.export import report
from src.export.report import (
    KEY_SOURCE_LABELS,
    LGPD_NOTE,
    REPORT_TITLE,
    SAFE_GLYPH,
    SECTION_HEADINGS,
)
from src.pipeline.evaluator import KeySource


def test_report_module_imports_cleanly() -> None:
    """EXPT-01/EXPT-03: the report module exposes its public constants."""
    assert report.REPORT_TITLE
    assert report.LGPD_NOTE
    assert report.SAFE_GLYPH
    assert report.KEY_SOURCE_LABELS


def test_lgpd_note_is_short_pt_br_with_retention_and_anonymization() -> None:
    """EXPT-03: the header note discloses data retention and anonymization in pt-BR."""
    note = LGPD_NOTE.strip()
    assert note
    assert "LGPD" in note
    assert "retenção" in note.lower()
    assert "anonimiz" in note.lower()
    assert "seguro" in note.lower()


def test_report_title_is_non_empty_pt_br() -> None:
    """EXPT-01: the report carries a pt-BR title."""
    assert REPORT_TITLE.strip()
    assert "Relatório" in REPORT_TITLE


def test_section_headings_are_non_empty_pt_br() -> None:
    """EXPT-01: every section heading is a non-empty pt-BR string."""
    assert len(SECTION_HEADINGS) == 6
    for heading in SECTION_HEADINGS:
        assert isinstance(heading, str)
        assert heading.strip()
    assert any(char in "".join(SECTION_HEADINGS) for char in "áéíóúâêôãõç")


def test_safe_glyph_is_ascii_question_mark() -> None:
    """EXPT-02 edge case: the fallback glyph is ASCII and font-encodable."""
    assert SAFE_GLYPH == "?"


def test_key_source_labels_are_non_empty_pt_br() -> None:
    """EXPT-01: both key sources have human-readable pt-BR labels."""
    assert set(KEY_SOURCE_LABELS) == {KeySource.UPLOADED, KeySource.AI_DERIVED}
    for label in KEY_SOURCE_LABELS.values():
        assert isinstance(label, str)
        assert label.strip()
        assert "Gabarito" in label
    assert len(set(KEY_SOURCE_LABELS.values())) == 2
