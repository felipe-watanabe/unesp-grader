"""Image normalization: proportional resize, CLAHE enhancement, data-URL encoding."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_EDGE_DEFAULT = 2048
PREPROCESSOR_VERSION = "1"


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
