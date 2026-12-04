"""Unit tests for the API loopback constants and upload safety guards."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from src.api import main
from src.api.main import ImageValidationError, validate_image_dimensions


def _png_bytes(width: int = 10, height: int = 10) -> bytes:
    """Render a solid PNG of the given dimensions in memory."""
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_loopback_host_and_port() -> None:
    """API-01: the API binds loopback only, never 0.0.0.0."""
    assert main.HOST == "127.0.0.1"
    assert main.PORT == 8000


def test_body_and_timeout_limits_are_positive() -> None:
    """API-04: a positive body cap and request timeout are configured."""
    assert main.MAX_BODY_BYTES > 0
    assert main.REQUEST_TIMEOUT_SECONDS > 0


def test_in_cap_image_passes() -> None:
    """API-05: an image within the dimension cap is accepted."""
    validate_image_dimensions(_png_bytes(16, 16), max_dimension=100)


def test_over_cap_image_raises() -> None:
    """API-05: an image above the dimension cap is rejected."""
    with pytest.raises(ImageValidationError):
        validate_image_dimensions(_png_bytes(200, 10), max_dimension=100)


def test_non_image_bytes_raise() -> None:
    """API-05: bytes that cannot be decoded as an image are rejected."""
    with pytest.raises(ImageValidationError):
        validate_image_dimensions(b"not an image at all")


def test_decompression_bomb_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """API-05: an image that trips Pillow's bomb guard is rejected."""
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    # 40 x 40 = 1600 pixels: above MAX_IMAGE_PIXELS -> bomb warning.
    with pytest.raises(ImageValidationError):
        validate_image_dimensions(_png_bytes(40, 40), max_dimension=100)
