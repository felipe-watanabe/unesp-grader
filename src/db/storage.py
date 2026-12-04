"""Filesystem storage for uploaded document files.

Files are written under ``get_uploads_dir()`` with a server-generated name
(``<sha256>.bin``); the user-supplied filename is kept only as sanitized
display metadata. The database is never touched here.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

from src.db.repository import get_uploads_dir

MAX_UPLOAD_DIMENSION = 8000


class DocumentTooLargeError(Exception):
    """Raised when an uploaded image exceeds the dimension cap."""


@dataclass(frozen=True)
class StoredFile:
    """Reference to one file written under the uploads directory."""

    storage_path: str
    sha256: str
    original_filename: str


def _sanitize_filename(original_filename: str) -> str:
    """Reduce ``original_filename`` to a safe display name with no path parts."""
    basename = original_filename.replace("\\", "/").rsplit("/", 1)[-1]
    printable = "".join(char for char in basename if char.isprintable()).strip()
    return printable or "documento"


def _image_size(data: bytes) -> tuple[int, int] | None:
    """Return the image dimensions, or ``None`` when ``data`` is not an image."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            return image.size
    except UnidentifiedImageError:
        return None


def save_document_file(data: bytes, *, original_filename: str) -> StoredFile:
    """Write ``data`` under the uploads directory and return its reference.

    Oversized images are rejected before anything is written. The on-disk name
    is the SHA-256 digest, so a hostile ``original_filename`` cannot escape the
    uploads directory.
    """
    display_name = _sanitize_filename(original_filename)
    size = _image_size(data)
    if size is not None and max(size) > MAX_UPLOAD_DIMENSION:
        raise DocumentTooLargeError(
            f"O documento «{display_name}» excede o limite de "
            f"{MAX_UPLOAD_DIMENSION} px por lado."
        )

    digest = hashlib.sha256(data).hexdigest()
    uploads_dir = get_uploads_dir()
    uploads_dir.mkdir(parents=True, exist_ok=True)
    path = uploads_dir / f"{digest}.bin"
    path.write_bytes(data)
    return StoredFile(
        storage_path=str(path),
        sha256=digest,
        original_filename=display_name,
    )
