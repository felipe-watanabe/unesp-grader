"""Unit tests for the vision preprocessor (image normalization)."""

from __future__ import annotations

from PIL import Image

from src.vision.preprocessor import PREPROCESSOR_VERSION, resize_longest_edge


def _rgb_image(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGB", size, "white")


def test_oversized_portrait_is_resized_to_2048_longest_edge() -> None:
    """VIS-02: an oversized portrait is capped at 2048 px, preserving aspect ratio."""
    result = resize_longest_edge(_rgb_image((3000, 4000)))

    assert result.size == (1536, 2048)


def test_oversized_landscape_is_resized_to_2048_longest_edge() -> None:
    """VIS-02: an oversized landscape is capped at 2048 px, preserving aspect ratio."""
    result = resize_longest_edge(_rgb_image((4000, 3000)))

    assert result.size == (2048, 1536)


def test_oversized_square_is_resized_to_2048_square() -> None:
    """VIS-02: an oversized square becomes 2048x2048."""
    result = resize_longest_edge(_rgb_image((3000, 3000)))

    assert result.size == (2048, 2048)


def test_image_within_the_bound_is_not_upscaled() -> None:
    """VIS-02 edge case: an image already smaller than 2048 px is returned unchanged."""
    image = _rgb_image((1200, 800))

    result = resize_longest_edge(image)

    assert result.size == (1200, 800)
    assert result is image


def test_image_at_the_2048_boundary_is_unchanged() -> None:
    """VIS-02 edge case: an image exactly at 2048 px is not resized."""
    image = _rgb_image((2048, 1200))

    result = resize_longest_edge(image)

    assert result.size == (2048, 1200)
    assert result is image


def test_preprocessor_version_is_importable_and_equals_one() -> None:
    """Cache key contract: PREPROCESSOR_VERSION is the string "1"."""
    assert PREPROCESSOR_VERSION == "1"
