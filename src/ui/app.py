"""pt-BR Streamlit thin client for the UNESP grader.

The script drives the question-grading flow by calling the local REST API
through :class:`src.ui.api_client.ApiClient`. It imports no backend package.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import streamlit as st

from src.ui.api_client import (
    ApiClient,
    ApiError,
    FilePayload,
    filter_empty_lines,
    generic_error_message,
    get_log_path,
)
from src.ui.models import (
    AI_DERIVED,
    ConfirmedQuestion,
    DetectedQuestion,
    EvaluationRequest,
    EvaluationResponse,
    Export,
    Feedback,
    HistoryRecord,
    Line,
    QuestionResult,
    Transcription,
    TranscriptionResponse,
)

MODE_QUESTION = "Questão Dissertativa"
MODE_ESSAY = "Redação UNESP"

logger = logging.getLogger(__name__)

STATEMENT_TEXT = "Texto"
STATEMENT_FILE = "Arquivo"
STATEMENT_EMBEDDED = "Já está na resposta"

STATE_RESPONSE = "response_transcription"
STATE_RESPONSE_FILES = "response_files_payload"
STATE_IGNORE_DRAFTS = "ignore_drafts"
STATE_EMBEDDED = "embedded_statement"
STATE_STATEMENT = "statement_transcription"
STATE_STATEMENT_MODE = "statement_mode"
STATE_STATEMENT_TEXT = "statement_text"
STATE_TEXT_QUESTIONS = "text_questions"
STATE_CONFIRMED = "confirmed_questions"
STATE_ANSWER_KEY = "answer_key_transcription"
STATE_EVALUATION = "evaluation_response"
STATE_EXPORT_CACHE = "export_cache"
STATE_HISTORY_SELECTION = "history_selection"
STATE_HISTORY_RECORD_ID = "history_record_id"
STATE_HISTORY_RECORD = "history_record"

UPLOAD_TYPES = ["pdf", "png", "jpg", "jpeg"]

DOCUMENT_TYPE_LABELS = {
    "response": "resposta do aluno",
    "statement": "enunciado",
    "answer_key": "espelho de resposta",
}
KEYRING_LABELS = {"keyring": "Chaveiro do sistema", "env": "Arquivo .env"}
DATABASE_LABELS = {"ok": "Disponível", "unavailable": "Indisponível"}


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
    _render_answer_key_step(client)
    response_lines, answer_key_lines = _render_transcriptions()
    _render_evaluate_step(client, response_lines, answer_key_lines)
    _render_history_record(client)


def _call[T](action: Callable[[], T]) -> T | None:
    """Run a client call, showing a pt-BR error message on failure."""
    try:
        return action()
    except ApiError as error:
        st.error(error.message)
    except Exception:
        # The UI must never surface a traceback to the user.
        logger.exception("Unexpected error in the UI.")
        st.error(generic_error_message(get_log_path()))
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
        st.divider()
        st.subheader("Histórico")
        _render_history_selector(client)


def _render_health_badge(client: ApiClient) -> None:
    try:
        health = client.health()
    except ApiError as error:
        st.error(error.message)
        return
    except Exception:
        # The UI must never surface a traceback to the user.
        logger.exception("Unexpected error while checking server health.")
        st.error(generic_error_message(get_log_path()))
        return

    if health.status == "ok":
        st.success("Servidor operacional")
    else:
        st.warning("Servidor com degradação")
    keyring_backend = KEYRING_LABELS.get(health.keyring_backend, health.keyring_backend)
    database = DATABASE_LABELS.get(health.database, health.database)
    st.caption(f"Provedor de IA: {health.gateway_provider}")
    st.caption(f"Credenciais: {keyring_backend}")
    st.caption(f"Banco de dados: {database}")


def _render_response_step(client: ApiClient) -> None:
    st.subheader("Resposta do aluno")
    uploaded = st.file_uploader(
        "Envie uma ou mais páginas da resposta (PDF ou imagem)",
        type=UPLOAD_TYPES,
        accept_multiple_files=True,
        key="response_files",
    )
    files = _file_payloads(uploaded) if uploaded else []

    # TODO: let the user reorder the uploaded pages manually (drag or up/down)
    # before transcribing. Applies to the response, statement, and answer_key
    # uploaders, which today rely only on the order Streamlit hands over.
    ignore_drafts = st.checkbox(
        "Ignorar rascunhos (fora da caixa de resposta)",
        value=True,
        key=STATE_IGNORE_DRAFTS,
    )
    if st.button("Transcrever", key="transcribe_response", disabled=not files):
        response = _call(
            lambda: client.transcribe(
                document_type="response", files=files, ignore_drafts=ignore_drafts
            )
        )
        if response is not None:
            st.session_state[STATE_RESPONSE] = response
            st.session_state[STATE_RESPONSE_FILES] = files
            # A new response invalidates the previously supplied statement,
            # its confirmed questions, and the answer key: grading against them
            # would silently drop the student's answers.
            st.session_state[STATE_STATEMENT] = None
            st.session_state[STATE_CONFIRMED] = []
            st.session_state[STATE_ANSWER_KEY] = None
            st.session_state.pop(STATE_TEXT_QUESTIONS, None)
            st.session_state.pop(STATE_EVALUATION, None)

    stored_response = _response_from_state()
    if stored_response is not None and stored_response.transcription.caixa_isolada is False:
        st.warning("Não foi possível isolar a caixa de resposta; transcrevendo a página inteira.")

    if _response_from_state() is not None:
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
        if not text:
            st.session_state[STATE_CONFIRMED] = []
            st.warning("Digite o enunciado para continuar.")
            return
        questions = _detect_text_questions(client, text)
        _render_question_checklist(questions, key_prefix="question_confirm_text")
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
            statement = _call(
                lambda: client.transcribe(
                    document_type="statement", files=files, ignore_drafts=False
                )
            )
            if statement is not None:
                st.session_state[STATE_STATEMENT] = statement
                st.session_state.pop(STATE_EVALUATION, None)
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
            statement = _call(
                lambda: client.transcribe(
                    document_type="statement",
                    files=files,
                    ignore_drafts=st.session_state.get(STATE_IGNORE_DRAFTS, True),
                )
            )
            if statement is not None:
                st.session_state[STATE_STATEMENT] = statement
                st.session_state.pop(STATE_EVALUATION, None)
                if statement.transcription.caixa_isolada is False:
                    st.warning(
                        "Não foi possível isolar a caixa de resposta; "
                        "transcrevendo a página inteira."
                    )

    statement = _statement_from_state()
    if statement is None:
        st.session_state[STATE_CONFIRMED] = []
        st.info("Transcreva o enunciado para detectar as questões.")
        return
    _render_statement_preview(statement)
    _render_question_checklist(
        list(statement.questions) if statement.questions else [],
        key_prefix=f"question_confirm_{statement.document_id}",
    )


def _on_statement_mode_change() -> None:
    """Keep the embedded checkbox and the statement state aligned with the mode."""
    st.session_state[STATE_STATEMENT] = None
    st.session_state[STATE_CONFIRMED] = []
    st.session_state.pop(STATE_EVALUATION, None)
    st.session_state[STATE_EMBEDDED] = (
        st.session_state.get(STATE_STATEMENT_MODE) == STATEMENT_EMBEDDED
    )


def _on_embedded_change() -> None:
    """Mirror the response-step checkbox into the statement mode selector."""
    if st.session_state.get(STATE_EMBEDDED, False):
        st.session_state[STATE_STATEMENT_MODE] = STATEMENT_EMBEDDED
    elif st.session_state.get(STATE_STATEMENT_MODE) == STATEMENT_EMBEDDED:
        st.session_state[STATE_STATEMENT_MODE] = STATEMENT_TEXT


def _detect_text_questions(client: ApiClient, text: str) -> list[DetectedQuestion]:
    """Detect typed-statement subitems, caching the result by the raw text."""
    cached = st.session_state.get(STATE_TEXT_QUESTIONS)
    if isinstance(cached, tuple) and cached[0] == text:
        cached_questions = cached[1]
        if isinstance(cached_questions, list):
            return cached_questions

    try:
        questions = client.detect_questions(text)
    except ApiError:
        # Keep the typed mode working while the loopback server is unreachable.
        questions = [DetectedQuestion(label="1", texto=text)]

    if len(questions) == 1 and questions[0].label == "":
        question = questions[0]
        questions = [
            DetectedQuestion(label="1", texto=question.texto, enunciado=question.enunciado)
        ]

    st.session_state[STATE_TEXT_QUESTIONS] = (text, questions)
    return questions


def _statement_from_state() -> TranscriptionResponse | None:
    statement = st.session_state.get(STATE_STATEMENT)
    return statement if isinstance(statement, TranscriptionResponse) else None


def _render_statement_preview(statement: TranscriptionResponse) -> None:
    with st.expander("Transcrição do enunciado"):
        st.caption(f"Documento {statement.document_id}")
        for line in statement.transcription.linhas:
            st.text(f"{line.numero}. {line.texto}")


def _render_question_checklist(questions: list[DetectedQuestion], *, key_prefix: str) -> None:
    if not questions:
        st.session_state[STATE_CONFIRMED] = []
        st.warning("Nenhuma questão foi detectada no enunciado.")
        return

    st.markdown("**Questões detectadas**")
    st.caption("Marque as questões que devem ser corrigidas.")
    confirmed: list[DetectedQuestion] = []
    for index, question in enumerate(questions):
        with st.container(border=True):
            checked = st.checkbox(
                f"Questão {question.label}",
                value=True,
                key=f"{key_prefix}_{index}",
            )
            st.text(question.texto)
        if checked:
            confirmed.append(question)
    st.session_state[STATE_CONFIRMED] = confirmed
    if not confirmed:
        st.warning("Confirme pelo menos uma questão para continuar.")


def _render_answer_key_step(client: ApiClient) -> None:
    st.subheader("Espelho de resposta (opcional)")
    st.caption("Sem espelho, a resposta correta será derivada por IA.")
    uploaded = st.file_uploader(
        "Envie uma ou mais páginas do espelho (PDF ou imagem)",
        type=UPLOAD_TYPES,
        accept_multiple_files=True,
        key="answer_key_files",
    )
    files = _file_payloads(uploaded) if uploaded else []
    if st.button("Transcrever espelho", key="transcribe_answer_key", disabled=not files):
        answer_key = _call(
            lambda: client.transcribe(document_type="answer_key", files=files, ignore_drafts=False)
        )
        if answer_key is not None:
            st.session_state[STATE_ANSWER_KEY] = answer_key
            st.session_state.pop(STATE_EVALUATION, None)


def _render_transcriptions() -> tuple[list[Line] | None, list[Line] | None]:
    response = _response_from_state()
    if response is None:
        st.info("Transcreva a resposta do aluno para continuar.")
        return None, None

    answer_key = _answer_key_from_state()
    st.subheader("Transcrições")
    st.caption("Revise as linhas transcritas antes de avaliar.")
    response_column, answer_key_column = st.columns(2)
    with response_column:
        st.markdown("**Resposta do aluno**")
        response_lines = _render_transcription_editor(
            response, key=f"response_editor_{response.document_id}"
        )
    answer_key_lines: list[Line] | None = None
    with answer_key_column:
        st.markdown("**Espelho de resposta**")
        if answer_key is None:
            st.info("Nenhum espelho enviado: a resposta correta será derivada por IA.")
        else:
            answer_key_lines = _render_transcription_editor(
                answer_key, key=f"answer_key_editor_{answer_key.document_id}"
            )
    return response_lines, answer_key_lines


def _render_evaluate_step(
    client: ApiClient,
    response_lines: list[Line] | None,
    answer_key_lines: list[Line] | None,
) -> None:
    st.subheader("Avaliação")
    confirmed = _confirmed_questions()
    max_scores: dict[str, float] = {}
    if confirmed:
        st.caption("Informe a pontuação máxima de cada questão.")
        for question in confirmed:
            max_scores[question.label] = st.number_input(
                f"Pontuação máxima da questão {question.label}",
                min_value=0.0,
                max_value=100.0,
                value=1.0,
                step=0.5,
                key=f"max_score_{question.label}",
            )
        if any(score <= 0 for score in max_scores.values()):
            st.warning("A pontuação máxima deve ser maior que zero.")
    else:
        st.warning("Confirme pelo menos uma questão para habilitar a avaliação.")

    response = _response_from_state()
    can_evaluate = (
        response is not None
        and response_lines is not None
        and bool(confirmed)
        and all(score > 0 for score in max_scores.values())
    )
    if st.button("Avaliar", type="primary", key="evaluate", disabled=not can_evaluate):
        if response is None or response_lines is None:
            st.error(generic_error_message(get_log_path()))
        else:
            request = _build_evaluation_request(
                response=response,
                response_lines=response_lines,
                answer_key=_answer_key_from_state(),
                answer_key_lines=answer_key_lines,
                confirmed=confirmed,
                max_scores=max_scores,
            )
            evaluation = _call(lambda: client.evaluate(request))
            if evaluation is not None:
                st.session_state[STATE_EVALUATION] = evaluation

    evaluation = st.session_state.get(STATE_EVALUATION)
    if isinstance(evaluation, EvaluationResponse):
        _render_results(evaluation)
        _render_export(client, evaluation.record_id)


def _build_evaluation_request(
    *,
    response: TranscriptionResponse,
    response_lines: list[Line],
    answer_key: TranscriptionResponse | None,
    answer_key_lines: list[Line] | None,
    confirmed: list[DetectedQuestion],
    max_scores: dict[str, float],
) -> EvaluationRequest:
    mode = st.session_state.get(STATE_STATEMENT_MODE, STATEMENT_TEXT)
    statement = _statement_from_state()
    statement_document_id = (
        None if mode == STATEMENT_TEXT or statement is None else statement.document_id
    )
    answer_key_transcription = (
        None
        if answer_key is None or answer_key_lines is None
        else _build_transcription(answer_key, answer_key_lines)
    )
    return EvaluationRequest(
        response_document_id=response.document_id,
        statement_document_id=statement_document_id,
        answer_key_document_id=None if answer_key is None else answer_key.document_id,
        response_transcription=_build_transcription(response, response_lines),
        answer_key_transcription=answer_key_transcription,
        questions=[
            ConfirmedQuestion(
                label=question.label,
                statement=question.texto,
                max_score=max_scores[question.label],
                enunciado=question.enunciado,
            )
            for question in confirmed
        ],
    )


def _build_transcription(source: TranscriptionResponse, edited: list[Line]) -> Transcription:
    """Drop empty edited lines, keeping the declared totals untouched."""
    return Transcription(
        linhas=filter_empty_lines(edited),
        total_linhas_validas=source.transcription.total_linhas_validas,
        observacoes_visuais=list(source.transcription.observacoes_visuais),
    )


def _render_results(evaluation: EvaluationResponse) -> None:
    st.subheader("Resultados")
    st.caption(f"Registro {evaluation.record_id}")
    st.metric(
        "Nota total",
        f"{evaluation.result.total_score:.2f} de {evaluation.result.total_max_score:.2f}",
    )
    for question in evaluation.result.questions:
        _render_question_result(question)


def _render_export(client: ApiClient, record_id: int) -> None:
    st.subheader("Baixar relatório")
    st.caption("O relatório inclui as questões corrigidas e a pontuação.")
    cache = _export_cache()
    pdf_column, markdown_column = st.columns(2)
    for fmt, label, column in (
        ("pdf", "Baixar PDF", pdf_column),
        ("md", "Baixar Markdown", markdown_column),
    ):
        cache_key = (record_id, fmt)
        export = cache.get(cache_key)
        if export is None:
            export = _fetch_export(client, record_id, fmt)
            if export is not None:
                cache[cache_key] = export
        if export is not None:
            column.download_button(
                label,
                data=export.content,
                file_name=export.filename,
                mime=export.media_type,
                key=f"download_{fmt}_{record_id}",
            )


def _fetch_export(client: ApiClient, record_id: int, fmt: str) -> Export | None:
    return _call(lambda: client.export_report(record_id, fmt))


def _export_cache() -> dict[tuple[int, str], Export]:
    cache = st.session_state.get(STATE_EXPORT_CACHE)
    if not isinstance(cache, dict):
        cache = {}
        st.session_state[STATE_EXPORT_CACHE] = cache
    return cache


def _render_history_selector(client: ApiClient) -> None:
    items = _call(client.list_history)
    if items is None:
        st.session_state[STATE_HISTORY_RECORD_ID] = None
        return
    if not items:
        st.caption("Nenhuma correção registrada.")
        st.session_state[STATE_HISTORY_RECORD_ID] = None
        return
    labels = [f"{item.created_at} · registro {item.id}" for item in items]
    record_ids = dict(zip(labels, (item.id for item in items), strict=True))
    selected = st.selectbox(
        "Correções anteriores",
        options=["—", *labels],
        key=STATE_HISTORY_SELECTION,
    )
    st.session_state[STATE_HISTORY_RECORD_ID] = record_ids.get(selected)


def _render_history_record(client: ApiClient) -> None:
    record_id = st.session_state.get(STATE_HISTORY_RECORD_ID)
    if not isinstance(record_id, int):
        return
    record = _history_record(client, record_id)
    if record is None:
        return

    st.subheader("Correção anterior")
    st.caption(f"Registro {record.id} · {record.created_at}")
    _render_history_questions(record)
    for question in record.results:
        _render_question_result(question)


def _history_record(client: ApiClient, record_id: int) -> HistoryRecord | None:
    cached = st.session_state.get(STATE_HISTORY_RECORD)
    if isinstance(cached, HistoryRecord) and cached.id == record_id:
        return cached
    record = _call(lambda: client.get_history(record_id))
    if record is not None:
        st.session_state[STATE_HISTORY_RECORD] = record
    return record


def _render_history_questions(record: HistoryRecord) -> None:
    if not record.questions:
        return
    st.markdown("**Questões identificadas**")
    for question in record.questions:
        with st.expander(f"Questão {question.label}"):
            st.text(question.text)
            st.markdown("**Trecho da resposta do aluno**", unsafe_allow_html=False)
            st.text(question.response_section)
            if question.answer_key_section is not None:
                st.markdown("**Trecho do espelho**", unsafe_allow_html=False)
                st.text(question.answer_key_section)


def _render_feedback(feedback: Feedback) -> None:
    """Render the three-part didactic feedback, skipping empty parts."""
    for heading, text in (
        ("O que você acertou", feedback.strengths),
        ("O que faltou ou está errado", feedback.gaps),
        ("Orientação de estudo", feedback.study_guidance),
    ):
        if text.strip():
            st.markdown(f"**{heading}**", unsafe_allow_html=False)
            st.markdown(text, unsafe_allow_html=False)


def _render_question_result(question: QuestionResult) -> None:
    with st.expander(
        f"Questão {question.label} — {question.score:.2f} de {question.max_score:.2f}",
        expanded=True,
    ):
        if question.key_source == AI_DERIVED or question.derived_answer is not None:
            st.markdown("**Resposta correta derivada por IA**")
            st.text(question.derived_answer or "")
        for step in question.steps:
            st.markdown(
                f"**Etapa {step.step}: {step.title}**",
                unsafe_allow_html=False,
            )
            st.caption(f"Pontuação parcial: {step.awarded_points:.2f} de {step.maximum_points:.2f}")
            st.markdown(step.rationale, unsafe_allow_html=False)
        st.markdown("**Parecer final**")
        _render_feedback(question.feedback)


def _confirmed_questions() -> list[DetectedQuestion]:
    questions = st.session_state.get(STATE_CONFIRMED)
    if not isinstance(questions, list):
        return []
    return [question for question in questions if isinstance(question, DetectedQuestion)]


def _response_from_state() -> TranscriptionResponse | None:
    response = st.session_state.get(STATE_RESPONSE)
    return response if isinstance(response, TranscriptionResponse) else None


def _answer_key_from_state() -> TranscriptionResponse | None:
    answer_key = st.session_state.get(STATE_ANSWER_KEY)
    return answer_key if isinstance(answer_key, TranscriptionResponse) else None


def _render_transcription_editor(response: TranscriptionResponse, *, key: str) -> list[Line]:
    """Render the editable line-by-line transcription and return its edited lines."""
    document_type = DOCUMENT_TYPE_LABELS.get(response.document_type, response.document_type)
    st.caption(f"Documento {response.document_id} · tipo: {document_type}")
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
    # TODO: natural-sort the payloads by filename (numeric-aware) so multi-select
    # uploads keep their reading order ("pagina-2" before "pagina-10"). The OS
    # file picker returns a multi-select alphabetically, and the true click order
    # is not recoverable from the browser, so filename order is the best proxy.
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
