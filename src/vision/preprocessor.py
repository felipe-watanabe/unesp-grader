"""Image normalization: proportional resize, CLAHE enhancement, data-URL encoding."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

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
