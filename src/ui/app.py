"""pt-BR Streamlit thin client for the UNESP grader.

The script drives the question-grading flow by calling the local REST API
through :class:`src.ui.api_client.ApiClient`. It imports no backend package.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import streamlit as st

from src.ui.api_client import GENERIC_ERROR_MESSAGE, ApiClient, ApiError, FilePayload
from src.ui.models import DetectedQuestion, Line, TranscriptionResponse

MODE_QUESTION = "Questão Dissertativa"
MODE_ESSAY = "Redação UNESP"

STATEMENT_TEXT = "Texto"
STATEMENT_FILE = "Arquivo"
STATEMENT_EMBEDDED = "Já está na resposta"

STATE_RESPONSE = "response_transcription"
STATE_RESPONSE_FILES = "response_files_payload"
STATE_EMBEDDED = "embedded_statement"
STATE_STATEMENT = "statement_transcription"
STATE_STATEMENT_MODE = "statement_mode"
STATE_STATEMENT_TEXT = "statement_text"
STATE_CONFIRMED = "confirmed_questions"

UPLOAD_TYPES = ["pdf", "png", "jpg", "jpeg"]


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
    _render_statement_step(client)


def _call[T](action: Callable[[], T]) -> T | None:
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
            on_change=_on_embedded_change,
        )


def _render_statement_step(client: ApiClient) -> None:
    st.subheader("Enunciado")
    mode = st.radio(
        "Como o enunciado será informado?",
        options=[STATEMENT_TEXT, STATEMENT_FILE, STATEMENT_EMBEDDED],
        index=0,
        horizontal=True,
        key=STATE_STATEMENT_MODE,
        on_change=_on_statement_mode_change,
    )

    if mode == STATEMENT_TEXT:
        st.text_area("Digite o enunciado", key=STATE_STATEMENT_TEXT, height=160)
        text = str(st.session_state.get(STATE_STATEMENT_TEXT, "")).strip()
        if text:
            st.session_state[STATE_CONFIRMED] = [DetectedQuestion(label="1", texto=text)]
        else:
            st.session_state[STATE_CONFIRMED] = []
            st.warning("Digite o enunciado para continuar.")
        return

    if mode == STATEMENT_FILE:
        uploaded = st.file_uploader(
            "Envie uma ou mais páginas do enunciado (PDF ou imagem)",
            type=UPLOAD_TYPES,
            accept_multiple_files=True,
            key="statement_files",
        )
        files = _file_payloads(uploaded) if uploaded else []
        if st.button("Transcrever enunciado", key="transcribe_statement", disabled=not files):
            statement = _call(lambda: client.transcribe(document_type="statement", files=files))
            if statement is not None:
                st.session_state[STATE_STATEMENT] = statement
    else:
        if not st.session_state.get(STATE_EMBEDDED, False):
            st.info("Marque «O enunciado já está na resposta do aluno» na etapa de resposta.")
            st.session_state[STATE_CONFIRMED] = []
            return
        st.caption("As questões serão detectadas a partir da resposta do aluno.")
        files = st.session_state.get(STATE_RESPONSE_FILES, [])
        if not files:
            st.warning("Transcreva a resposta do aluno antes de detectar as questões.")
            st.session_state[STATE_CONFIRMED] = []
            return
        if st.button("Detectar questões na resposta", key="detect_embedded_statement"):
            statement = _call(lambda: client.transcribe(document_type="statement", files=files))
            if statement is not None:
                st.session_state[STATE_STATEMENT] = statement

    statement = _statement_from_state()
    if statement is None:
        st.session_state[STATE_CONFIRMED] = []
        st.info("Transcreva o enunciado para detectar as questões.")
        return
    _render_statement_preview(statement)
    _render_question_checklist(statement)


def _on_statement_mode_change() -> None:
    """Keep the embedded checkbox and the statement state aligned with the mode."""
    st.session_state[STATE_STATEMENT] = None
    st.session_state[STATE_CONFIRMED] = []
    st.session_state[STATE_EMBEDDED] = (
        st.session_state.get(STATE_STATEMENT_MODE) == STATEMENT_EMBEDDED
    )


def _on_embedded_change() -> None:
    """Mirror the response-step checkbox into the statement mode selector."""
    if st.session_state.get(STATE_EMBEDDED, False):
        st.session_state[STATE_STATEMENT_MODE] = STATEMENT_EMBEDDED
    elif st.session_state.get(STATE_STATEMENT_MODE) == STATEMENT_EMBEDDED:
        st.session_state[STATE_STATEMENT_MODE] = STATEMENT_TEXT


def _statement_from_state() -> TranscriptionResponse | None:
    statement = st.session_state.get(STATE_STATEMENT)
    return statement if isinstance(statement, TranscriptionResponse) else None


def _render_statement_preview(statement: TranscriptionResponse) -> None:
    with st.expander("Transcrição do enunciado"):
        st.caption(f"Documento {statement.document_id}")
        for line in statement.transcription.linhas:
            st.text(f"{line.numero}. {line.texto}")


def _render_question_checklist(statement: TranscriptionResponse) -> None:
    questions = list(statement.questions) if statement.questions else []
    if not questions:
        st.session_state[STATE_CONFIRMED] = []
        st.warning("Nenhuma questão foi detectada no enunciado.")
        return

    st.markdown("**Questões detectadas**")
    st.caption("Marque as questões que devem ser corrigidas.")
    confirmed: list[DetectedQuestion] = []
    for question in questions:
        with st.container(border=True):
            checked = st.checkbox(
                f"Questão {question.label}",
                value=True,
                key=f"question_confirm_{statement.document_id}_{question.label}",
            )
            st.text(question.texto)
        if checked:
            confirmed.append(question)
    st.session_state[STATE_CONFIRMED] = confirmed
    if not confirmed:
        st.warning("Confirme pelo menos uma questão para continuar.")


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
