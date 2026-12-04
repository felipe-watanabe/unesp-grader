"""FastAPI application factory, loopback constants, and upload safety guards."""

from __future__ import annotations

import io
import warnings

from PIL import Image, UnidentifiedImageError

from src.db.storage import MAX_UPLOAD_DIMENSION

HOST = "127.0.0.1"
PORT = 8000
MAX_BODY_BYTES = 50 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 300.0

# Defense in depth: Pillow rejects any image whose pixel count exceeds this
# bound (warning above it, error above twice it) before we ever resize it.
MAX_IMAGE_PIXELS = 50_000_000

if Image.MAX_IMAGE_PIXELS is None:  # pragma: no cover - Pillow sets it by default
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class ImageValidationError(Exception):
    """Raised when an uploaded image is undecodable or exceeds the safety cap."""


def validate_image_dimensions(
    data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION
) -> None:
    """Reject undecodable images and images wider/taller than ``max_dimension``.

    Decompression bombs are surfaced by Pillow as a warning (above
    ``Image.MAX_IMAGE_PIXELS``) or an error (above twice it); both are treated
    as validation failures. PDFs are validated separately by 04-vision's page
    dimension cap.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                width, height = image.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageValidationError("Imagem excede o limite permitido.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageValidationError("Documento inválido ou ilegível.") from exc

    if max(width, height) > max_dimension:
        raise ImageValidationError("Imagem excede o limite permitido.")
