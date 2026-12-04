"""pt-BR Streamlit thin client for the UNESP grader.

The script drives the question-grading flow by calling the local REST API
through :class:`src.ui.api_client.ApiClient`. It imports no backend package.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import streamlit as st

from src.ui.api_client import GENERIC_ERROR_MESSAGE, ApiClient, ApiError, FilePayload
from src.ui.models import Line, TranscriptionResponse

MODE_QUESTION = "Questão Dissertativa"
MODE_ESSAY = "Redação UNESP"

STATE_RESPONSE = "response_transcription"
STATE_RESPONSE_FILES = "response_files_payload"
STATE_EMBEDDED = "embedded_statement"

UPLOAD_TYPES = ["pdf", "png", "jpg", "jpeg"]

T = TypeVar("T")


@st.cache_resource
def get_client() -> ApiClient:
    """Return one pooled HTTP client shared across Streamlit reruns."""
    return ApiClient()


def main() -> None:
    """Render the whole page."""
    st.set_page_config(page_title="Corretor UNESP", page_icon="📝", layout="wide")
    client = get_client()

    _render_sidebar(client)

    st.title("Corretor UNESP")
    st.caption("Correção de questões dissertativas da segunda fase da UNESP.")
    _render_response_step(client)


def _call(action: Callable[[], T]) -> T | None:
    """Run a client call, showing a pt-BR error message on failure."""
    try:
        return action()
    except ApiError as error:
        st.error(error.message)
    except Exception:
        # The UI must never surface a traceback to the user.
        st.error(GENERIC_ERROR_MESSAGE)
    return None


def _render_sidebar(client: ApiClient) -> None:
    with st.sidebar:
        st.header("Configurações")
        _render_health_badge(client)
        st.divider()
        st.radio(
            "Modo de avaliação",
            options=[MODE_QUESTION, MODE_ESSAY],
            index=0,
            captions=[
                "Correção de questões dissertativas.",
                "Disponível em uma versão futura.",
            ],
            disabled=True,
            key="mode",
        )


def _render_health_badge(client: ApiClient) -> None:
    try:
        health = client.health()
    except ApiError as error:
        st.error(error.message)
        return
    except Exception:
        # The UI must never surface a traceback to the user.
        st.error(GENERIC_ERROR_MESSAGE)
        return

    if health.status == "ok":
        st.success("Servidor operacional")
    else:
        st.warning("Servidor com degradação")
    st.caption(f"Provedor de IA: {health.gateway_provider}")
    st.caption(f"Credenciais: {health.keyring_backend}")
    st.caption(f"Banco de dados: {health.database}")


def _render_response_step(client: ApiClient) -> None:
    st.subheader("Resposta do aluno")
    uploaded = st.file_uploader(
        "Envie uma ou mais páginas da resposta (PDF ou imagem)",
        type=UPLOAD_TYPES,
        accept_multiple_files=True,
        key="response_files",
    )
    files = _file_payloads(uploaded) if uploaded else []

    if st.button("Transcrever", key="transcribe_response", disabled=not files):
        response = _call(lambda: client.transcribe(document_type="response", files=files))
        if response is not None:
            st.session_state[STATE_RESPONSE] = response
            st.session_state[STATE_RESPONSE_FILES] = files

    response = st.session_state.get(STATE_RESPONSE)
    if isinstance(response, TranscriptionResponse):
        _render_transcription_editor(response, key=f"response_editor_{response.document_id}")
        st.checkbox(
            "O enunciado já está na resposta do aluno",
            key=STATE_EMBEDDED,
        )


def _render_transcription_editor(response: TranscriptionResponse, *, key: str) -> list[Line]:
    """Render the editable line-by-line transcription and return its edited lines."""
    st.caption(f"Documento {response.document_id} · tipo: {response.document_type}")
    rows = [{"numero": line.numero, "texto": line.texto} for line in response.transcription.linhas]
    edited: Any = st.data_editor(
        rows,
        key=key,
        hide_index=True,
        num_rows="fixed",
        column_config={
            "numero": st.column_config.NumberColumn("Linha", disabled=True),
            "texto": st.column_config.TextColumn("Texto"),
        },
    )
    return _edited_lines(edited)


def _edited_lines(edited: Any) -> list[Line]:
    """Map the data editor rows back to wire lines."""
    lines: list[Line] = []
    for row in edited:
        lines.append(Line(numero=int(row["numero"]), texto=str(row["texto"] or "")))
    return lines


def _file_payloads(uploaded: list[Any]) -> list[FilePayload]:
    """Convert Streamlit uploads into ``(filename, bytes, mime)`` payloads."""
    payloads: list[FilePayload] = []
    for item in uploaded:
        payloads.append(
            (
                str(item.name),
                bytes(item.getvalue()),
                str(item.type or "application/octet-stream"),
            )
        )
    return payloads


main()
