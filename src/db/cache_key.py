"""Deterministic composition of the OCR transcription cache key.

The format is
``<image_sha256>:<ocr_model>:<preprocessor_version>:<draft_flag>``. The ``:``
separator is unambiguous because none of the components can contain it: the
image digest is lowercase hexadecimal, model slugs contain only ``/``, ``-``,
``.`` and word characters, preprocessor versions are numeric strings, and the
draft flag is one of two fixed literals. The four fixed fields always appear in
that order, so two distinct inputs can never compose the same key.
"""

from __future__ import annotations


def cache_key_for(
    image_sha256: str,
    ocr_model: str,
    preprocessor_version: str,
    *,
    ignore_drafts: bool = False,
) -> str:
    """Return the OCR cache key for a preprocessed image and OCR configuration.

    ``image_sha256`` is the hex digest of the enhanced image bytes consumed by
    OCR, ``ocr_model`` is the resolved model slug, ``preprocessor_version`` is
    the preprocessing contract version that produced those bytes, and
    ``ignore_drafts`` selects the transcription mode so draft-filtered and
    full-page transcriptions never share a key.
    """
    draft_flag = "drafts" if ignore_drafts else "nodrafts"
    return f"{image_sha256}:{ocr_model}:{preprocessor_version}:{draft_flag}"
