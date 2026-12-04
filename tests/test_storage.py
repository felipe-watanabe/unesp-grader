"""Integration tests for filesystem document storage (PERS-04)."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image

from src.db import storage

pytestmark = pytest.mark.integration


def _png_bytes(*, width: int = 100, height: int = 100) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def uploads_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "uploads"
    monkeypatch.setattr(storage, "get_uploads_dir", lambda: directory)
    return directory


def test_save_creates_uploads_dir_and_writes_the_file(uploads_dir: Path) -> None:
    """PERS-04: the uploads directory is created on first use and holds the file."""
    stored = storage.save_document_file(_png_bytes(), original_filename="resposta.png")

    assert uploads_dir.is_dir()
    stored_path = Path(stored.storage_path)
    assert stored_path.is_file()
    assert stored_path.parent == uploads_dir


def test_returned_sha256_matches_hashlib(uploads_dir: Path) -> None:
    """PERS-04: the stored checksum is the SHA-256 of the uploaded bytes."""
    data = _png_bytes()

    stored = storage.save_document_file(data, original_filename="resposta.png")

    assert stored.sha256 == hashlib.sha256(data).hexdigest()


def test_on_disk_bytes_round_trip(uploads_dir: Path) -> None:
    """PERS-04: the file on disk contains exactly the uploaded bytes."""
    data = _png_bytes()

    stored = storage.save_document_file(data, original_filename="resposta.png")

    assert Path(stored.storage_path).read_bytes() == data


def test_oversized_image_is_rejected_before_any_write(uploads_dir: Path) -> None:
    """PERS-04 edge case: an image above the cap raises and writes nothing."""
    data = _png_bytes(width=storage.MAX_UPLOAD_DIMENSION + 1, height=1)

    with pytest.raises(storage.DocumentTooLargeError) as excinfo:
        storage.save_document_file(data, original_filename="gigante.png")

    assert "gigante.png" in str(excinfo.value)
    assert not uploads_dir.exists()


def test_image_within_the_cap_is_stored(uploads_dir: Path) -> None:
    """PERS-04: an image at the dimension cap is accepted and written."""
    assert storage.MAX_UPLOAD_DIMENSION == 8000
    data = _png_bytes(width=storage.MAX_UPLOAD_DIMENSION, height=2)

    stored = storage.save_document_file(data, original_filename="limite.png")

    assert Path(stored.storage_path).is_file()


def test_hostile_filename_does_not_escape_uploads(uploads_dir: Path, tmp_path: Path) -> None:
    """PERS-04 edge case: the on-disk name is the digest, not the user path."""
    data = _png_bytes()

    stored = storage.save_document_file(data, original_filename="../../etc/passwd")

    stored_path = Path(stored.storage_path)
    assert stored_path.parent == uploads_dir
    assert stored_path.name == f"{stored.sha256}.bin"
    assert stored.original_filename == "passwd"
    assert not (tmp_path / "etc").exists()
    assert not (tmp_path / "passwd").exists()
