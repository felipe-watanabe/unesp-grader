"""Unit tests for PDF rasterization in the vision preprocessor."""

from __future__ import annotations

import base64
import io

import pymupdf as fitz
import pytest
from PIL import Image

from src.vision.preprocessor import (
    PdfRasterizationError,
    pdf_to_data_urls,
    rasterize_pdf,
)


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


def _filled_pdf_bytes(colours: list[tuple[float, float, float]]) -> bytes:
    document = fitz.open()
    for colour in colours:
        page = document.new_page(width=595, height=842)
        page.draw_rect(page.rect, color=None, fill=colour)
    return document.tobytes()


def _reopen_data_url(url: str) -> Image.Image:
    payload = base64.b64decode(url.split(",", 1)[1])
    return Image.open(io.BytesIO(payload))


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


def test_page_at_dimension_cap_is_accepted() -> None:
    """VIS-08: a page whose pixel dimension equals the 8000 px cap is rasterized."""
    # 2880 pt at 200 dpi == exactly 8000 px; the short edge stays under the pixel cap.
    pages = rasterize_pdf(_pdf_bytes([(2880, 100)]))

    assert len(pages) == 1
    assert max(pages[0].size) == 8000


def test_page_one_point_over_dimension_cap_is_rejected() -> None:
    """VIS-08: a page just over the 8000 px cap is rejected before rasterization."""
    with pytest.raises(PdfRasterizationError, match=r"limite"):
        rasterize_pdf(_pdf_bytes([(2881, 100)]))


def test_two_page_pdf_preserves_page_order() -> None:
    """VIS-07: page 1's red marker lands in the first result; page 2 is blue."""
    results = pdf_to_data_urls(_filled_pdf_bytes([(1.0, 0.0, 0.0), (0.0, 0.0, 1.0)]), dpi=100)

    assert len(results) == 2
    first = _reopen_data_url(results[0].original).convert("RGB")
    second = _reopen_data_url(results[1].original).convert("RGB")
    first_pixel = first.getpixel((200, 200))
    second_pixel = second.getpixel((200, 200))
    assert isinstance(first_pixel, tuple) and isinstance(second_pixel, tuple)
    assert first_pixel[0] > 200 and first_pixel[2] < 60
    assert second_pixel[2] > 200 and second_pixel[0] < 60


def test_original_data_urls_have_image_prefix() -> None:
    """VIS-07: every page's original is a Base64 image data URL."""
    results = pdf_to_data_urls(_filled_pdf_bytes([(1.0, 1.0, 1.0)]), dpi=100)

    assert all(
        result.original.startswith("data:image/") and ";base64," in result.original
        for result in results
    )


def test_enhanced_data_urls_have_image_prefix() -> None:
    """VIS-07: every page's enhanced derivative is a Base64 image data URL."""
    results = pdf_to_data_urls(_filled_pdf_bytes([(1.0, 1.0, 1.0)]), dpi=100)

    assert all(
        result.enhanced.startswith("data:image/") and ";base64," in result.enhanced
        for result in results
    )


def test_decoded_originals_are_normalized_colour_images() -> None:
    """VIS-06: each original is capped at the 2048 px longest edge in colour."""
    results = pdf_to_data_urls(_filled_pdf_bytes([(0.5, 0.5, 0.5)]), dpi=200)

    original = _reopen_data_url(results[0].original)
    assert max(original.size) == 2048
    assert original.mode == "RGB"


def test_decoded_enhanced_images_are_grayscale() -> None:
    """VIS-06: each enhanced derivative is the grayscale CLAHE image."""
    results = pdf_to_data_urls(_filled_pdf_bytes([(0.5, 0.5, 0.5)]), dpi=100)

    enhanced = _reopen_data_url(results[0].enhanced)
    assert enhanced.mode == "L"
    assert enhanced.size == _reopen_data_url(results[0].original).size


def test_encrypted_pdf_propagates_rasterization_error() -> None:
    """VIS-07 edge case: pdf_to_data_urls surfaces the encrypted-document error."""
    with pytest.raises(PdfRasterizationError):
        pdf_to_data_urls(_encrypted_pdf_bytes())
