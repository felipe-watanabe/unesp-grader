"""Image normalization: proportional resize, CLAHE enhancement, data-URL encoding."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import cv2
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageOps

MAX_EDGE_DEFAULT = 2048
PREPROCESSOR_VERSION = "1"
MAX_RASTERIZE_DIMENSION = 8000
MAX_RASTERIZE_PIXELS = 40_000_000


def resize_longest_edge(
    image: Image.Image, *, max_edge: int = MAX_EDGE_DEFAULT
) -> Image.Image:
    """Resize proportionally so the longest edge is at most ``max_edge``.

    The image is never upscaled: when its longest edge is already within the
    bound, it is returned unchanged.
    """
    width, height = image.size
    longest_edge = max(width, height)
    if longest_edge <= max_edge:
        return image
    if width >= height:
        new_size = (max_edge, max(1, round(height * max_edge / width)))
    else:
        new_size = (max(1, round(width * max_edge / height)), max_edge)
    return image.resize(new_size, Image.Resampling.LANCZOS)


def apply_clahe(
    image: Image.Image,
    *,
    clip_limit: float = 2.0,
    tile_grid_size: tuple[int, int] = (8, 8),
) -> Image.Image:
    """Return a CLAHE contrast-enhanced grayscale derivative of ``image``."""
    grayscale = np.array(image.convert("L"), dtype=np.uint8)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
    enhanced = clahe.apply(grayscale)
    return Image.fromarray(enhanced, mode="L")


@dataclass(frozen=True)
class ProcessedImage:
    """A normalized page image and its CLAHE-enhanced grayscale derivative."""

    original: Image.Image
    enhanced: Image.Image


@dataclass(frozen=True)
class ProcessedImageDataUrls:
    """Data-URL encodings of a normalized page image and its enhanced derivative."""

    original: str
    enhanced: str


def normalize_image(
    image: Image.Image, *, max_edge: int = MAX_EDGE_DEFAULT
) -> ProcessedImage:
    """Normalize orientation and size, and derive a CLAHE-enhanced grayscale copy."""
    original = resize_longest_edge(ImageOps.exif_transpose(image), max_edge=max_edge)
    return ProcessedImage(original=original, enhanced=apply_clahe(original))


def image_to_data_url(image: Image.Image, *, format: str = "PNG") -> str:
    """Encode ``image`` as a Base64 data URL in ``format`` (PNG by default)."""
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/{format.lower()};base64,{encoded}"


class PdfRasterizationError(Exception):
    """Raised when a PDF document cannot be rasterized into page images."""


def _reject_oversized_page(number: int, width: int, height: int, source: str) -> None:
    if max(width, height) > MAX_RASTERIZE_DIMENSION or width * height > MAX_RASTERIZE_PIXELS:
        raise PdfRasterizationError(
            f"A página {number} do documento «{source}» excede o limite de "
            f"rasterização ({MAX_RASTERIZE_DIMENSION} px por lado e "
            f"{MAX_RASTERIZE_PIXELS} pixels no total)."
        )


def rasterize_pdf(
    data: bytes, *, dpi: int = 200, source: str = "PDF"
) -> list[Image.Image]:
    """Rasterize every PDF page into a separate image, in page order.

    Oversized pages are rejected from their geometry before any rasterization.
    """
    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PdfRasterizationError(
            f"Não foi possível abrir o documento «{source}»: "
            "arquivo inválido ou corrompido."
        ) from exc
    try:
        if document.needs_pass:
            raise PdfRasterizationError(
                f"O documento «{source}» está protegido por senha e não pode ser "
                "processado."
            )
        pages: list[Image.Image] = []
        for index in range(document.page_count):
            page = document.load_page(index)
            width = round(page.rect.width * dpi / 72)
            height = round(page.rect.height * dpi / 72)
            _reject_oversized_page(index + 1, width, height, source)
            pixmap = page.get_pixmap(dpi=dpi)
            pages.append(
                Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            )
        return pages
    except PdfRasterizationError:
        raise
    except Exception as exc:
        raise PdfRasterizationError(
            f"Não foi possível renderizar o documento «{source}»."
        ) from exc
    finally:
        document.close()


def pdf_to_data_urls(
    data: bytes, *, dpi: int = 200
) -> list[ProcessedImageDataUrls]:
    """Normalize every PDF page and encode its original and enhanced data URLs."""
    pages = rasterize_pdf(data, dpi=dpi)
    return [
        ProcessedImageDataUrls(
            original=image_to_data_url(processed.original),
            enhanced=image_to_data_url(processed.enhanced),
        )
        for processed in (normalize_image(page) for page in pages)
    ]
