"""Unit tests for the vision preprocessor (image normalization)."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

from src.vision.preprocessor import (
    PREPROCESSOR_VERSION,
    apply_clahe,
    normalize_image,
    resize_longest_edge,
)


def _rgb_image(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGB", size, "white")


def _low_contrast_gradient(size: tuple[int, int] = (256, 64)) -> Image.Image:
    ramp = np.tile(np.linspace(110, 130, size[0], dtype=np.uint8), (size[1], 1))
    return Image.fromarray(ramp, mode="L")


def _histogram_spread(image: Image.Image) -> int:
    values = np.asarray(image)
    return int(values.max()) - int(values.min())


def _jpeg_with_orientation(size: tuple[int, int], orientation: int) -> Image.Image:
    exif = Image.Exif()
    exif[0x0112] = orientation
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="JPEG", exif=exif)
    buffer.seek(0)
    return Image.open(buffer)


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


def test_clahe_widens_histogram_spread_on_low_contrast_input() -> None:
    """VIS-03: faint low-contrast content gains contrast after CLAHE."""
    image = _low_contrast_gradient()

    result = apply_clahe(image)

    assert _histogram_spread(result) > _histogram_spread(image)


def test_clahe_returns_single_channel_image_with_same_size() -> None:
    """VIS-03: the CLAHE derivative is grayscale "L" at the input dimensions."""
    image = _low_contrast_gradient((320, 200))

    result = apply_clahe(image)

    assert result.mode == "L"
    assert result.size == (320, 200)


def test_clahe_is_deterministic() -> None:
    """Success criteria: identical inputs yield byte-identical CLAHE output."""
    image = _low_contrast_gradient()

    assert apply_clahe(image).tobytes() == apply_clahe(image).tobytes()


def test_clahe_accepts_rgb_input_and_converts_to_grayscale() -> None:
    """VIS-03: a colour input is converted to "L" before enhancement."""
    image = _rgb_image((80, 60))

    result = apply_clahe(image)

    assert result.mode == "L"
    assert result.size == (80, 60)


def test_exif_orientation_six_is_rotated_upright() -> None:
    """VIS-01: EXIF orientation 6 rotates a landscape image to upright portrait."""
    image = _jpeg_with_orientation((100, 60), 6)

    result = normalize_image(image)

    assert result.original.size == (60, 100)


def test_image_without_exif_is_not_rotated() -> None:
    """VIS-01 edge case: no EXIF metadata means no rotation."""
    image = _rgb_image((100, 60))

    result = normalize_image(image)

    assert result.original.size == (100, 60)


def test_oversized_image_is_capped_and_enhanced_shares_dimensions() -> None:
    """VIS-02/VIS-03: the normalized original is capped at 2048 px and the enhanced copy matches."""
    image = _rgb_image((3000, 4000))

    result = normalize_image(image)

    assert result.original.size == (1536, 2048)
    assert result.enhanced.size == (1536, 2048)


def test_colour_original_stays_rgb_while_enhanced_is_grayscale() -> None:
    """VIS-03: the original keeps its colour mode; the enhanced derivative is "L"."""
    image = _rgb_image((200, 100))

    result = normalize_image(image)

    assert result.original.mode == "RGB"
    assert result.enhanced.mode == "L"


def test_enhanced_is_a_grayscale_clahe_derivative_of_the_same_size() -> None:
    """VIS-03: the enhanced image is a same-size grayscale CLAHE derivative."""
    image = _low_contrast_gradient((200, 100))

    result = normalize_image(image)

    assert result.enhanced.mode == "L"
    assert result.enhanced.size == result.original.size == (200, 100)
    assert _histogram_spread(result.enhanced) > _histogram_spread(result.original)
