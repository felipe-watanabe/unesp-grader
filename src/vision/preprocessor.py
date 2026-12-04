"""Image normalization: proportional resize, CLAHE enhancement, data-URL encoding."""

from __future__ import annotations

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
