"""Unit tests for the Stage 1 transcription contract, prompt, and config."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from src.core.config import Settings
from src.gateway.client import GatewayClient
from src.pipeline.transcriber import (
    FIGURA_MARKER,
    ILEGIVEL_MARKER,
    RASURA_MARKER,
    SYSTEM_PROMPT,
    Transcription,
    TranscriptionConfigError,
    TranscriptionLine,
    build_messages,
    compute_total_linhas_validas,
    resolve_ocr_model,
    transcribe,
)


def test_transcription_line_exposes_numero_and_texto() -> None:
    """TRSC-05: a line carries an integer index and its verbatim text."""
    line = TranscriptionLine(numero=1, texto="resposta do aluno")

    assert TranscriptionLine.model_fields["numero"].annotation is int
    assert TranscriptionLine.model_fields["texto"].annotation is str
    assert line.numero == 1
    assert line.texto == "resposta do aluno"


def test_transcription_exposes_expected_fields_with_defaults() -> None:
    """TRSC-05/DRFT-06: the document shape carries the isolation field and defaults."""
    assert set(Transcription.model_fields) == {
        "linhas",
        "total_linhas_validas",
        "observacoes_visuais",
        "caixa_isolada",
    }

    transcription = Transcription(linhas=[], total_linhas_validas=0)

    assert transcription.observacoes_visuais == []
    assert transcription.caixa_isolada is None


def test_model_validate_json_round_trips_spec_shape() -> None:
    """TRSC-05: the spec's JSON shape parses and round-trips without loss."""
    payload = (
        '{"linhas": [{"numero": 1, "texto": "resposta do aluno"}], '
        '"total_linhas_validas": 1, '
        '"observacoes_visuais": ["mancha no canto"]}'
    )

    transcription = Transcription.model_validate_json(payload)

    assert transcription.linhas[0].numero == 1
    assert transcription.linhas[0].texto == "resposta do aluno"
    assert transcription.total_linhas_validas == 1
    assert transcription.observacoes_visuais == ["mancha no canto"]
    assert Transcription.model_validate_json(transcription.model_dump_json()) == transcription


def test_transcription_line_rejects_missing_or_ill_typed_numero() -> None:
    """TRSC-05: ``numero`` is required and must be an integer."""
    with pytest.raises(ValidationError):
        TranscriptionLine.model_validate({"texto": "sem número"})

    with pytest.raises(ValidationError):
        TranscriptionLine.model_validate({"numero": "um", "texto": "tipo inválido"})


def test_system_prompt_is_non_empty_pt_br_and_requests_json() -> None:
    """TRSC-05: the prompt is written in pt-BR and specifies the JSON output shape."""
    prompt = SYSTEM_PROMPT.lower()

    assert SYSTEM_PROMPT.strip()
    assert "você" in prompt
    assert "transcreva" in prompt
    assert "linha" in prompt
    assert " you " not in prompt
    assert " the " not in prompt
    for field in (
        "linhas",
        "numero",
        "texto",
        "total_linhas_validas",
        "observacoes_visuais",
    ):
        assert field in prompt


def test_system_prompt_enumerates_physical_lines() -> None:
    """TRSC-01: each physical line is enumerated with ``[L01]``, ``[L02]``, …"""
    assert "[L01]" in SYSTEM_PROMPT
    assert "[L02]" in SYSTEM_PROMPT
    assert "linhas físicas" in SYSTEM_PROMPT


def test_system_prompt_mandates_verbatim_preservation() -> None:
    """TRSC-02: spelling, accentuation, punctuation, capitalization, hyphenation are kept."""
    prompt = SYSTEM_PROMPT.lower()

    for aspect in ("ortografia", "acentuação", "pontuação", "maiúsculas", "hifenização"):
        assert aspect in prompt
    assert "nunca corrija" in prompt


def test_system_prompt_marks_crossed_out_and_illegible_text() -> None:
    """TRSC-03/TRSC-04: crossed-out and illegible text receive their markers."""
    prompt = SYSTEM_PROMPT.lower()

    assert RASURA_MARKER in SYSTEM_PROMPT
    assert ILEGIVEL_MARKER in SYSTEM_PROMPT
    assert "risc" in prompt
    assert "ilegível" in prompt


def test_system_prompt_marks_uncertain_text_without_self_correction() -> None:
    """TRSC-04: on any doubt (full or partial) the model marks it, never self-corrects."""
    prompt = SYSTEM_PROMPT.lower()

    assert "dúvida" in prompt
    assert "total ou parcial" in prompt
    assert "nunca tente adivinhar" in prompt
    assert "completar" in prompt
    assert "corrigir por conta própria" in prompt


def test_system_prompt_marks_embedded_figures() -> None:
    """TRSC-10: embedded images and drawings are flagged with the figure marker."""
    prompt = SYSTEM_PROMPT.lower()

    assert FIGURA_MARKER in SYSTEM_PROMPT
    assert "figura" in prompt
    assert "desenho" in prompt
    assert "imagem" in prompt


def test_marker_constants_have_exact_values_and_appear_in_prompt() -> None:
    """TRSC-03/TRSC-04/TRSC-10: the prompt uses the marker constants by value."""
    assert RASURA_MARKER == "[RASURA]"
    assert ILEGIVEL_MARKER == "[ILEGÍVEL]"
    assert FIGURA_MARKER == "[FIGURA]"
    assert RASURA_MARKER in SYSTEM_PROMPT
    assert ILEGIVEL_MARKER in SYSTEM_PROMPT
    assert FIGURA_MARKER in SYSTEM_PROMPT


def test_resolve_ocr_model_returns_configured_model() -> None:
    """TRSC-06: a non-empty ``OCR_MODEL`` is used as-is."""
    settings = Settings(ocr_model="deepseek-flash", ocr_model_fallbacks="backup-model")

    assert resolve_ocr_model(settings) == "deepseek-flash"


def test_resolve_ocr_model_falls_back_to_first_entry() -> None:
    """TRSC-06: an empty ``OCR_MODEL`` selects the first fallback."""
    settings = Settings(ocr_model="", ocr_model_fallbacks="deepseek-flash")

    assert resolve_ocr_model(settings) == "deepseek-flash"


def test_resolve_ocr_model_skips_blank_fallback_entries() -> None:
    """TRSC-06: blank entries in the comma-separated chain are skipped."""
    settings = Settings(ocr_model="", ocr_model_fallbacks="a,, b")

    assert resolve_ocr_model(settings) == "a"


def test_resolve_ocr_model_raises_when_nothing_is_configured() -> None:
    """TRSC-06: fail fast when neither ``OCR_MODEL`` nor the fallbacks resolve."""
    settings = Settings(ocr_model="", ocr_model_fallbacks="")

    with pytest.raises(TranscriptionConfigError, match="OCR_MODEL"):
        resolve_ocr_model(settings)


ENHANCED_DATA_URL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg=="


def test_build_messages_starts_with_system_prompt() -> None:
    """TRSC-01: the first message is the diplomatic system prompt."""
    messages = build_messages(ENHANCED_DATA_URL)

    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}


def test_build_messages_adds_a_user_message() -> None:
    """TRSC-01: the second message is the user turn carrying the page image."""
    messages = build_messages(ENHANCED_DATA_URL)

    assert len(messages) == 2
    assert messages[1]["role"] == "user"


def test_build_messages_user_content_is_an_image_url_part() -> None:
    """TRSC-01: the user content is one OpenAI ``image_url`` part."""
    messages = build_messages(ENHANCED_DATA_URL)

    content = messages[1]["content"]
    assert isinstance(content, list)
    assert content == [
        {"type": "image_url", "image_url": {"url": ENHANCED_DATA_URL}},
    ]


def test_build_messages_embeds_the_data_url_byte_for_byte() -> None:
    """TRSC-01: the data URL reaches the request unmodified."""
    data_url = "data:image/jpeg;base64,/9j/4AAQ+/w=="
    messages = build_messages(data_url)

    embedded = messages[1]["content"][0]["image_url"]["url"]
    assert embedded == data_url
    assert len(embedded) == len(data_url)


def _lines(*textos: str) -> list[TranscriptionLine]:
    """Build numbered lines from the supplied texts."""
    return [
        TranscriptionLine(numero=index, texto=texto) for index, texto in enumerate(textos, start=1)
    ]


def test_total_excludes_blank_lines() -> None:
    """TRSC-05 edge: empty and whitespace-only lines are not valid."""
    assert compute_total_linhas_validas(_lines("", "   \n\t ")) == 0


def test_total_excludes_fully_crossed_out_lines() -> None:
    """TRSC-05 edge: a line made only of crossed-out markers is not valid."""
    assert compute_total_linhas_validas(_lines("[RASURA]", "[RASURA] [RASURA]")) == 0


def test_total_excludes_fully_illegible_lines() -> None:
    """TRSC-05 edge: a line made only of illegible markers is not valid."""
    assert compute_total_linhas_validas(_lines("[ILEGÍVEL]", "[ILEGÍVEL] [ILEGÍVEL]")) == 0


def test_total_counts_partially_crossed_out_line() -> None:
    """TRSC-05 edge: a line with some visible text is valid even if partly crossed out."""
    assert compute_total_linhas_validas(_lines("resposta [RASURA] correta")) == 1


def test_total_counts_partially_illegible_line() -> None:
    """TRSC-05 edge: a line with some visible text is valid even if partly illegible."""
    assert compute_total_linhas_validas(_lines("resposta [ILEGÍVEL] correta")) == 1


def test_total_counts_normal_line() -> None:
    """TRSC-05: an ordinary line counts as valid."""
    assert compute_total_linhas_validas(_lines("resposta do aluno")) == 1


def test_total_of_empty_lines_list_is_zero() -> None:
    """TRSC-05 edge: no lines means no valid lines."""
    assert compute_total_linhas_validas([]) == 0


def test_total_of_mixed_list_matches_the_valid_lines() -> None:
    """TRSC-05: only non-blank, not wholly crossed-out/illegible lines count."""
    linhas = _lines(
        "",
        "resposta um",
        "[RASURA] [RASURA]",
        "[ILEGÍVEL]",
        "resposta [RASURA] dois",
        "   ",
    )

    assert compute_total_linhas_validas(linhas) == 2


def _gateway(*pages: Transcription) -> tuple[GatewayClient, AsyncMock]:
    """Build a fake gateway whose ``complete`` yields the supplied pages in order."""
    complete = AsyncMock(side_effect=list(pages))
    client = cast(GatewayClient, SimpleNamespace(complete=complete))
    return client, complete


async def test_transcribe_single_page_uses_resolved_model_and_response_model() -> None:
    """TRSC-01/TRSC-06: one page means one completion with the resolved model."""
    settings = Settings(ocr_model="deepseek-flash", ocr_model_fallbacks="")
    page = Transcription(
        linhas=[TranscriptionLine(numero=1, texto="linha um")],
        total_linhas_validas=1,
        observacoes_visuais=["mancha no canto"],
    )
    client, complete = _gateway(page)

    result = await transcribe([ENHANCED_DATA_URL], client=client, settings=settings)

    complete.assert_awaited_once_with(
        build_messages(ENHANCED_DATA_URL),
        model="deepseek-flash",
        response_model=Transcription,
        supports_structured_outputs=False,
    )
    assert result.linhas == [TranscriptionLine(numero=1, texto="linha um")]
    assert result.total_linhas_validas == 1
    assert result.observacoes_visuais == ["mancha no canto"]


async def test_transcribe_two_pages_keeps_order_and_continuous_numbering() -> None:
    """Multi-page edge: pages are called in order and lines are renumbered continuously."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    first = Transcription(
        linhas=_lines("primeira", "segunda"),
        total_linhas_validas=2,
    )
    second = Transcription(
        linhas=_lines("terceira"),
        total_linhas_validas=1,
    )
    client, complete = _gateway(first, second)

    result = await transcribe(
        ["data:image/png;base64,p1", "data:image/png;base64,p2"],
        client=client,
        settings=settings,
    )

    assert complete.await_count == 2
    urls = [call.args[0][1]["content"][0]["image_url"]["url"] for call in complete.await_args_list]
    assert urls == ["data:image/png;base64,p1", "data:image/png;base64,p2"]
    assert [line.numero for line in result.linhas] == [1, 2, 3]
    assert [line.texto for line in result.linhas] == ["primeira", "segunda", "terceira"]


async def test_transcribe_overrides_the_model_total_with_the_local_count() -> None:
    """TRSC-05: the model's ``total_linhas_validas`` is ignored and recomputed."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    page = Transcription(
        linhas=_lines("linha válida", "[RASURA]"),
        total_linhas_validas=99,
    )
    client, _ = _gateway(page)

    result = await transcribe([ENHANCED_DATA_URL], client=client, settings=settings)

    assert result.total_linhas_validas == 1


async def test_transcribe_passes_verbatim_text_and_figure_markers_through() -> None:
    """TRSC-02/TRSC-10: spelling errors and ``[FIGURA]`` markers are not corrected."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    page = Transcription(
        linhas=_lines(
            "resposta erada com errro",
            "[FIGURA] gráfico da função",
            "outra [ILEGÍVEL] linha",
        ),
        total_linhas_validas=3,
    )
    client, _ = _gateway(page)

    result = await transcribe([ENHANCED_DATA_URL], client=client, settings=settings)

    assert [line.texto for line in result.linhas] == [
        "resposta erada com errro",
        "[FIGURA] gráfico da função",
        "outra [ILEGÍVEL] linha",
    ]
    assert result.total_linhas_validas == 3


async def test_transcribe_forwards_the_structured_outputs_flag() -> None:
    """Structured-outputs capability is forwarded to the gateway call."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    page = Transcription(
        linhas=_lines("linha um"),
        total_linhas_validas=1,
    )
    client, complete = _gateway(page)

    await transcribe(
        [ENHANCED_DATA_URL],
        client=client,
        settings=settings,
        supports_structured_outputs=True,
    )

    call = complete.await_args
    assert call is not None
    assert call.kwargs["supports_structured_outputs"] is True


def test_transcription_caixa_isolada_defaults_to_none() -> None:
    """DRFT-06: the isolation field is unset when the option was not requested."""
    transcription = Transcription(linhas=[], total_linhas_validas=0)

    assert transcription.caixa_isolada is None
    assert Transcription.model_fields["caixa_isolada"].default is None


def test_build_messages_includes_draft_rule_when_ignore_drafts_true() -> None:
    """DRFT-02/DRFT-06: the flag adds the out-of-box exclusion rule and report field."""
    messages = build_messages(ENHANCED_DATA_URL, ignore_drafts=True)

    system_content = messages[0]["content"]
    assert "fora da caixa" in system_content
    assert "caixa_isolada" in system_content
    assert "página inteira" in system_content


def test_build_messages_omits_draft_rule_when_ignore_drafts_false() -> None:
    """DRFT-03: without the flag the prompt keeps the full-page transcription rules."""
    messages = build_messages(ENHANCED_DATA_URL)

    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert "caixa_isolada" not in SYSTEM_PROMPT
    assert "fora da caixa" not in SYSTEM_PROMPT


async def test_transcribe_marks_box_isolated_when_all_pages_report_true() -> None:
    """DRFT-06 edge: a multi-page response is isolated only when every page is."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    first = Transcription(
        linhas=_lines("primeira"),
        total_linhas_validas=1,
        caixa_isolada=True,
    )
    second = Transcription(
        linhas=_lines("segunda"),
        total_linhas_validas=1,
        caixa_isolada=True,
    )
    client, complete = _gateway(first, second)

    result = await transcribe(
        ["data:image/png;base64,p1", "data:image/png;base64,p2"],
        client=client,
        settings=settings,
        ignore_drafts=True,
    )

    assert result.caixa_isolada is True
    systems = [call.args[0][0]["content"] for call in complete.await_args_list]
    assert all("caixa_isolada" in system for system in systems)


async def test_transcribe_marks_box_not_isolated_when_any_page_reports_false() -> None:
    """DRFT-06 edge: one page without an isolated box forces the fallback signal."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    first = Transcription(
        linhas=_lines("primeira"),
        total_linhas_validas=1,
        caixa_isolada=True,
    )
    second = Transcription(
        linhas=_lines("segunda"),
        total_linhas_validas=1,
        caixa_isolada=False,
    )
    client, _ = _gateway(first, second)

    result = await transcribe(
        ["data:image/png;base64,p1", "data:image/png;base64,p2"],
        client=client,
        settings=settings,
        ignore_drafts=True,
    )

    assert result.caixa_isolada is False


async def test_transcribe_treats_missing_page_report_as_not_isolated() -> None:
    """DRFT-06: an unknown per-page report is treated conservatively as not isolated."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    page = Transcription(
        linhas=_lines("linha um"),
        total_linhas_validas=1,
        caixa_isolada=None,
    )
    client, _ = _gateway(page)

    result = await transcribe(
        [ENHANCED_DATA_URL],
        client=client,
        settings=settings,
        ignore_drafts=True,
    )

    assert result.caixa_isolada is False


async def test_transcribe_leaves_caixa_isolada_none_when_ignore_drafts_false() -> None:
    """DRFT-03: full-page transcription keeps the isolation signal unset."""
    settings = Settings(ocr_model="ocr-model", ocr_model_fallbacks="")
    page = Transcription(
        linhas=_lines("linha um"),
        total_linhas_validas=1,
    )
    client, _ = _gateway(page)

    result = await transcribe([ENHANCED_DATA_URL], client=client, settings=settings)

    assert result.caixa_isolada is None
