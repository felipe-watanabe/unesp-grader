"""Unit tests for the OCR cache-key composition helper (PERS-02)."""

from __future__ import annotations

from src.db.cache_key import cache_key_for

_SHA_A = "a" * 64
_SHA_B = "b" * 64
_MODEL = "deepseek-flash"
_VERSION = "1"


def test_cache_key_is_deterministic_across_calls() -> None:
    """PERS-02: identical inputs always compose an identical key."""
    first = cache_key_for(_SHA_A, _MODEL, _VERSION)
    second = cache_key_for(_SHA_A, _MODEL, _VERSION)

    assert first == second


def test_different_image_sha256_changes_the_key() -> None:
    """PERS-02: a different preprocessed image yields a different key."""
    assert cache_key_for(_SHA_A, _MODEL, _VERSION) != cache_key_for(_SHA_B, _MODEL, _VERSION)


def test_different_ocr_model_changes_the_key() -> None:
    """PERS-02: a different OCR model yields a different key."""
    assert cache_key_for(_SHA_A, "deepseek-flash", _VERSION) != cache_key_for(
        _SHA_A, "deepseek-v4-pro", _VERSION
    )


def test_different_preprocessor_version_changes_the_key() -> None:
    """PERS-02: a preprocessor change invalidates the cache key."""
    assert cache_key_for(_SHA_A, _MODEL, "1") != cache_key_for(_SHA_A, _MODEL, "2")


def test_key_contains_all_components_in_fixed_order() -> None:
    """PERS-02: the key joins all three components with an unambiguous order."""
    key = cache_key_for(_SHA_A, _MODEL, _VERSION)

    assert key == f"{_SHA_A}:{_MODEL}:{_VERSION}"
    assert key.split(":") == [_SHA_A, _MODEL, _VERSION]
