"""Diplomatic, verbatim transcription of exam answer sheets.

Stage 1 of the grading pipeline. The models defined here are the data contract
shared by the transcriber, the gateway call, and downstream grading.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.core.config import Settings, get_settings
from src.gateway.client import GatewayClient

RASURA_MARKER = "[RASURA]"
ILEGIVEL_MARKER = "[ILEGÍVEL]"
FIGURA_MARKER = "[FIGURA]"

SYSTEM_PROMPT = f"""Você é um transcritor diplomático de provas manuscritas.

Sua tarefa é transcrever o documento exatamente como ele foi escrito, linha por
linha, sem interpretar, corrigir ou resumir.

Regras de transcrição:
1. Transcreva o texto seguindo as linhas físicas da folha, na ordem em que aparecem.
2. Enumere cada linha física com o rótulo [L01], [L02], [L03] e assim por diante,
   começando sempre em [L01].
3. Preserve literalmente a ortografia, a acentuação, a pontuação, o uso de
   maiúsculas e minúsculas e a hifenização originais. Nunca corrija erros de
   escrita, mesmo quando parecerem óbvios ou quando houver dúvida sobre a leitura.
4. Se uma palavra ou trecho estiver riscado, marque-o com {RASURA_MARKER} na
   posição original, sem remover o restante da linha.
5. Se uma palavra, trecho ou sentença for ilegível, ou se você tiver qualquer
   dúvida sobre a leitura (total ou parcial), marque-o com {ILEGIVEL_MARKER} na
   posição original. Em caso de dúvida ou de falha total ou parcial na
   transcrição, nunca tente adivinhar, completar ou corrigir por conta própria:
   registre {ILEGIVEL_MARKER} em vez de arriscar uma leitura.
6. Se houver imagem, figura ou desenho incorporado, registre {FIGURA_MARKER} na
   posição em que ele aparece.
7. Não acrescente conteúdo que não exista no documento e não omita nenhum texto
   visível.

Formato de saída:
Responda somente com um objeto JSON válido, sem comentários e sem markdown, com
esta estrutura:
{{
  "linhas": [{{"numero": 1, "texto": "conteúdo verbatim da linha"}}],
  "total_linhas_validas": 0,
  "observacoes_visuais": ["observações sobre rasuras, figuras ou qualidade da imagem"]
}}

O campo "numero" é o índice da linha física, começando em 1. O campo "texto"
contém apenas o conteúdo verbatim da linha, sem o rótulo [L01].
"total_linhas_validas" conta as linhas que não estão em branco, totalmente
riscadas ou totalmente ilegíveis. "observacoes_visuais" lista observações sobre
elementos visuais relevantes.
"""

DRAFT_IGNORE_RULE = """
Regras adicionais para ignorar rascunhos:
8. Ignore todo conteúdo manuscrito que esteja fora da caixa de resposta
   delimitada ("RESOLUÇÃO E RESPOSTA"). Mantenha o texto impresso do enunciado
   e o conteúdo manuscrito dentro da caixa; descarte rascunhos, anotações e
   cálculos escritos fora da caixa de resposta.
9. Inclua no objeto JSON de saída o campo booleano "caixa_isolada". Use true
   quando a caixa de resposta foi isolada e os rascunhos foram excluídos; use
   false quando não foi possível isolar a caixa, caso em que você deve
   transcrever a página inteira sem filtro.
"""


class TranscriptionLine(BaseModel):
    """One physical line of a transcribed document."""

    numero: int
    texto: str


class Transcription(BaseModel):
    """A full document transcription returned by the OCR model."""

    linhas: list[TranscriptionLine]
    total_linhas_validas: int
    observacoes_visuais: list[str] = Field(default_factory=list)
    caixa_isolada: bool | None = None


class TranscriptionConfigError(Exception):
    """Raised when no OCR model can be resolved from configuration."""


def resolve_ocr_model(settings: Settings | None = None) -> str:
    """Return the configured OCR model, walking the fallback chain if needed.

    ``settings.ocr_model`` wins when set; otherwise the first non-empty entry of
    ``settings.ocr_model_fallbacks`` is used. Raises ``TranscriptionConfigError``
    when neither resolves.
    """
    resolved = settings if settings is not None else get_settings()

    model = resolved.ocr_model.strip()
    if model:
        return model

    for fallback in resolved.ocr_model_fallback_list:
        if fallback:
            return fallback

    raise TranscriptionConfigError(
        "Nenhum modelo de OCR configurado: defina OCR_MODEL ou OCR_MODEL_FALLBACKS."
    )


def build_messages(enhanced_data_url: str, *, ignore_drafts: bool = False) -> list[dict]:
    """Build the multimodal messages for one enhanced page image.

    The image data URL is embedded verbatim in an OpenAI ``image_url`` part.
    When ``ignore_drafts`` is set, the system prompt also carries the pt-BR rule
    that excludes out-of-box handwriting and requests the ``caixa_isolada``
    report field.
    """
    system_content = f"{SYSTEM_PROMPT}{DRAFT_IGNORE_RULE}" if ignore_drafts else SYSTEM_PROMPT
    return [
        {"role": "system", "content": system_content},
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": enhanced_data_url}},
            ],
        },
    ]


def _is_blank(texto: str) -> bool:
    """Return True when the line has no visible content."""
    return texto.strip() == ""


def _is_fully_rasurada(texto: str) -> bool:
    """Return True when every token of the line is the crossed-out marker."""
    tokens = texto.split()
    return bool(tokens) and all(token == RASURA_MARKER for token in tokens)


def _is_fully_ilegivel(texto: str) -> bool:
    """Return True when every token of the line is the illegible marker."""
    tokens = texto.split()
    return bool(tokens) and all(token == ILEGIVEL_MARKER for token in tokens)


def compute_total_linhas_validas(linhas: list[TranscriptionLine]) -> int:
    """Count lines that are non-blank and not wholly crossed-out or illegible."""
    return sum(
        1
        for line in linhas
        if not _is_blank(line.texto)
        and not _is_fully_rasurada(line.texto)
        and not _is_fully_ilegivel(line.texto)
    )


async def transcribe(
    enhanced_data_urls: list[str],
    *,
    client: GatewayClient,
    settings: Settings | None = None,
    supports_structured_outputs: bool = False,
    ignore_drafts: bool = False,
) -> Transcription:
    """Transcribe one or more enhanced page images, in order.

    Each page is a separate completion; lines are merged in page order with
    continuous 1-based numbering. ``total_linhas_validas`` is recomputed from the
    merged lines instead of trusting the model's own count. When ``ignore_drafts``
    is set, each page also reports whether its answer box was isolated;
    ``caixa_isolada`` merges to ``True`` only when every page isolated its box and
    stays ``None`` when the flag is off.
    """
    model = resolve_ocr_model(settings)
    merged: list[TranscriptionLine] = []
    observacoes_visuais: list[str] = []
    caixa_isolada_pages: list[bool] = []

    for enhanced_data_url in enhanced_data_urls:
        page = await client.complete(
            build_messages(enhanced_data_url, ignore_drafts=ignore_drafts),
            model=model,
            response_model=Transcription,
            supports_structured_outputs=supports_structured_outputs,
        )
        merged.extend(
            TranscriptionLine(numero=len(merged) + 1, texto=line.texto) for line in page.linhas
        )
        observacoes_visuais.extend(page.observacoes_visuais)
        caixa_isolada_pages.append(page.caixa_isolada is True)

    return Transcription(
        linhas=merged,
        total_linhas_validas=compute_total_linhas_validas(merged),
        observacoes_visuais=observacoes_visuais,
        caixa_isolada=all(caixa_isolada_pages) if ignore_drafts else None,
    )
