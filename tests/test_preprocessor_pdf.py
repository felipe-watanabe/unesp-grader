"""Unit tests for PDF rasterization in the vision preprocessor."""

from __future__ import annotations

import pytest
import pymupdf as fitz

from src.vision.preprocessor import PdfRasterizationError, rasterize_pdf


def _pdf_bytes(sizes: list[tuple[float, float]]) -> bytes:
    document = fitz.open()
    for width, height in sizes:
        page = document.new_page(width=width, height=height)
        page.insert_text((72, 72), "Test page", fontsize=24)
    return document.tobytes()


def _encrypted_pdf_bytes() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Confidential", fontsize=24)
    return document.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="user-secret",
    )


def test_single_page_pdf_yields_one_image() -> None:
    """VIS-05: a one-page PDF yields exactly one page image."""
    pages = rasterize_pdf(_pdf_bytes([(595, 842)]))

    assert len(pages) == 1


def test_two_page_pdf_yields_two_distinct_images_in_order() -> None:
    """VIS-05: every page becomes its own image."""
    pages = rasterize_pdf(_pdf_bytes([(595, 842), (842, 595)]))

    assert len(pages) == 2
    assert pages[0].size != pages[1].size


def test_page_pixel_dimensions_match_requested_dpi() -> None:
    """VIS-05: rasterization honours the requested DPI (A4 at 150 dpi)."""
    pages = rasterize_pdf(_pdf_bytes([(595, 842)]), dpi=150)

    assert abs(pages[0].width - 1240) <= 2
    assert abs(pages[0].height - 1754) <= 2


def test_encrypted_pdf_raises_rasterization_error_naming_source() -> None:
    """VIS-05 edge case: an encrypted document is rejected with a named error."""
    with pytest.raises(PdfRasterizationError, match=r"prova\.pdf"):
        rasterize_pdf(_encrypted_pdf_bytes(), source="prova.pdf")


def test_corrupt_bytes_raise_rasterization_error() -> None:
    """VIS-05 edge case: unreadable bytes are rejected with a clear error."""
    with pytest.raises(PdfRasterizationError):
        rasterize_pdf(b"this is not a PDF document", source="corrompido.pdf")


def test_page_exceeding_rasterization_cap_is_rejected_before_rasterizing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """VIS-08: an oversized page is rejected from its geometry, never rasterized."""
    rasterized: list[int] = []

    def fail_get_pixmap(page: fitz.Page, **kwargs: object) -> fitz.Pixmap:
        rasterized.append(1)
        raise AssertionError("get_pixmap must not run for an oversized page")

    monkeypatch.setattr(fitz.Page, "get_pixmap", fail_get_pixmap)

    with pytest.raises(PdfRasterizationError, match=r"limite"):
        rasterize_pdf(_pdf_bytes([(5000, 5000)]))

    assert rasterized == []
