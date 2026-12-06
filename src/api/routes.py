"""The versioned API router and its endpoint handlers."""

from __future__ import annotations

import base64
import hashlib
import io
from pathlib import Path
from typing import Annotated, Literal, cast

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from PIL import Image

from src.api.schemas import (
    DetectQuestionsRequest,
    DocumentReference,
    EvaluationRequest,
    EvaluationResponse,
    FileReference,
    HealthResponse,
    HistoryItem,
    HistoryQuestion,
    HistoryRecord,
    TranscriptionResponse,
)
from src.core.config import Settings, get_settings
from src.core.secrets import keyring_backend_status
from src.core.version import get_version
from src.db.cache_key import cache_key_for
from src.db.repository import DocumentRecord, Repository, SessionRecord
from src.db.storage import save_document_file
from src.export.report import build_report_content, render_markdown, render_pdf
from src.gateway.client import GatewayClient
from src.pipeline.evaluator import (
    EnunciadoInput,
    EnunciadoSource,
    EvaluationResult,
    QuestionInput,
    grade_questions,
)
from src.pipeline.questions import (
    Question,
    detect_questions,
    detect_questions_from_text,
    match_sections,
)
from src.pipeline.transcriber import resolve_ocr_model
from src.pipeline.transcriber import transcribe as run_transcription
from src.vision.preprocessor import (
    PREPROCESSOR_VERSION,
    image_to_data_url,
    normalize_image,
    pdf_to_data_urls,
)

router = APIRouter(prefix="/api/v1")

DocumentType = Literal["response", "statement", "answer_key"]


async def _get_repository(request: Request) -> Repository:
    """Return the app's lazy ``Repository``, connecting it on first use."""
    repository: Repository | None = getattr(request.app.state, "repository", None)
    if repository is None:
        db_path = getattr(request.app.state, "db_path", None)
        repository = Repository(db_path)
        await repository.connect()
        request.app.state.repository = repository
    return repository


async def _get_gateway_client(request: Request) -> GatewayClient:
    """Return the injected gateway client, building a lazy per-app one if absent."""
    client: GatewayClient | None = getattr(request.app.state, "gateway_client", None)
    if client is None:
        client = GatewayClient(getattr(request.app.state, "settings", None))
        request.app.state.gateway_client = client
    return client


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Report service health without ever exposing a raw credential."""
    database = "unavailable"
    try:
        repository = await _get_repository(request)
        if await repository.check_database_ready():
            database = "ok"
    except Exception:
        database = "unavailable"

    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        gateway_provider=get_settings().gateway_provider,
        keyring_backend=keyring_backend_status(),
        database=database,
        version=get_version(),
    )


def _settings_for(request: Request) -> Settings:
    """Return the app's configured settings, falling back to the process ones."""
    settings: Settings | None = getattr(request.app.state, "settings", None)
    return settings if settings is not None else get_settings()


def _data_url_to_bytes(data_url: str) -> bytes:
    """Decode the Base64 payload of a ``data:`` URL."""
    _, _, payload = data_url.partition(",")
    return base64.b64decode(payload)


def _looks_like_pdf(data: bytes, content_type: str | None, filename: str) -> bool:
    """Decide whether an upload is a PDF from its magic bytes, type, or extension."""
    if data.startswith(b"%PDF-"):
        return True
    if content_type == "application/pdf":
        return True
    return filename.lower().endswith(".pdf")


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe(
    request: Request,
    files: Annotated[list[UploadFile], File()],
    document_type: Annotated[str, Form()],
    ignore_drafts: Annotated[bool, Form()] = False,
) -> TranscriptionResponse:
    """Transcribe one or more uploaded files into a stored logical document."""
    if document_type not in {"response", "statement", "answer_key"}:
        raise HTTPException(status_code=400, detail="Tipo de documento inválido.")

    from src.api.main import validate_image_dimensions

    repository = await _get_repository(request)
    client = await _get_gateway_client(request)
    settings = _settings_for(request)

    enhanced_urls: list[str] = []
    original_urls: list[str] = []
    original_files: list[tuple[bytes, str]] = []
    key_hasher = hashlib.sha256()

    for upload in files:
        data = await upload.read()
        filename = upload.filename or "documento"
        original_files.append((data, filename))
        if _looks_like_pdf(data, upload.content_type, filename):
            for page in pdf_to_data_urls(data):
                enhanced_urls.append(page.enhanced)
                original_urls.append(page.original)
                key_hasher.update(_data_url_to_bytes(page.enhanced))
        else:
            validate_image_dimensions(data)
            with Image.open(io.BytesIO(data)) as image:
                processed = normalize_image(image)
            enhanced_url = image_to_data_url(processed.enhanced)
            enhanced_urls.append(enhanced_url)
            original_urls.append(image_to_data_url(processed.original))
            key_hasher.update(_data_url_to_bytes(enhanced_url))

    cache_key = cache_key_for(
        key_hasher.hexdigest(),
        resolve_ocr_model(settings),
        PREPROCESSOR_VERSION,
        ignore_drafts=ignore_drafts,
    )
    transcription = await repository.get_cached_transcription(cache_key)
    if transcription is None:
        transcription = await run_transcription(
            enhanced_urls,
            client=client,
            settings=settings,
            ignore_drafts=ignore_drafts,
        )
        await repository.put_cached_transcription(cache_key, transcription)

    stored_files = [
        save_document_file(data, original_filename=filename) for data, filename in original_files
    ]
    document_id = await repository.save_document(kind=document_type, files=stored_files)

    questions = detect_questions(transcription) if document_type == "statement" else None
    return TranscriptionResponse(
        document_id=document_id,
        document_type=cast(DocumentType, document_type),
        transcription=transcription,
        questions=questions,
    )


@router.post("/detect-questions", response_model=list[Question])
async def detect_questions_route(payload: DetectQuestionsRequest) -> list[Question]:
    """Detect the questions (subitems) in a raw typed statement."""
    return detect_questions_from_text(payload.text)


def _document_image_data_urls(document: DocumentRecord) -> list[str]:
    """Reload a document's stored files as colour (original) image data URLs."""
    data_urls: list[str] = []
    for stored_file in document.files:
        data = Path(stored_file.storage_path).read_bytes()
        if data.startswith(b"%PDF-"):
            data_urls.extend(page.original for page in pdf_to_data_urls(data))
        else:
            with Image.open(io.BytesIO(data)) as image:
                processed = normalize_image(image)
            data_urls.append(image_to_data_url(processed.original))
    return data_urls


@router.post("/evaluate", response_model=EvaluationResponse)
async def evaluate(payload: EvaluationRequest, request: Request) -> EvaluationResponse:
    """Grade each confirmed question and persist the resulting session."""
    repository = await _get_repository(request)
    client = await _get_gateway_client(request)
    settings = _settings_for(request)

    response_document = await repository.get_document(payload.response_document_id)
    if response_document is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")

    answer_key_document: DocumentRecord | None = None
    answer_key_image_data_urls: list[str] | None = None
    if payload.answer_key_document_id is not None:
        answer_key_document = await repository.get_document(payload.answer_key_document_id)
        if answer_key_document is None:
            raise HTTPException(status_code=404, detail="Documento não encontrado.")
        if answer_key_document.kind != "answer_key":
            raise HTTPException(
                status_code=400,
                detail="Tipo de espelho de correção não suportado.",
            )
        answer_key_image_data_urls = _document_image_data_urls(answer_key_document)

    statement_document: DocumentRecord | None = None
    if payload.statement_document_id is not None:
        statement_document = await repository.get_document(payload.statement_document_id)
        if statement_document is None:
            raise HTTPException(status_code=404, detail="Documento não encontrado.")

    questions = [
        Question(label=question.label, texto=question.statement, enunciado=question.enunciado)
        for question in payload.questions
    ]
    response_sections = match_sections(payload.response_transcription, questions)
    answer_key_sections = (
        match_sections(payload.answer_key_transcription, questions)
        if payload.answer_key_transcription is not None
        else {}
    )

    question_inputs = [
        QuestionInput(
            label=question.label,
            statement=question.statement,
            response_section=response_sections.get(question.label, ""),
            answer_key_section=answer_key_sections.get(question.label),
            max_score=question.max_score,
            enunciado=question.enunciado,
        )
        for question in payload.questions
    ]

    if statement_document is not None and statement_document.files:
        enunciado = EnunciadoInput(
            source=EnunciadoSource.FILE,
            image_data_urls=_document_image_data_urls(statement_document),
        )
    else:
        enunciado = EnunciadoInput(
            source=EnunciadoSource.TEXT,
            text="\n".join(question.statement for question in payload.questions).strip()
            or "Questão sem enunciado.",
        )

    result = await grade_questions(
        questions=question_inputs,
        enunciado=enunciado,
        student_image_data_urls=_document_image_data_urls(response_document),
        answer_key_image_data_urls=answer_key_image_data_urls,
        client=client,
        settings=settings,
    )

    record_id = await repository.create_session(
        response_document_id=response_document.id,
        statement_document_id=(statement_document.id if statement_document is not None else None),
        answer_key_document_id=(
            answer_key_document.id if answer_key_document is not None else None
        ),
        response_transcription=payload.response_transcription,
        statement_transcription=None,
        answer_key_transcription=payload.answer_key_transcription,
        questions=questions,
        response_sections=response_sections,
        answer_key_sections=answer_key_sections,
        results=result.questions,
    )
    return EvaluationResponse(record_id=record_id, result=result)


@router.get("/history", response_model=list[HistoryItem])
async def list_history(request: Request) -> list[HistoryItem]:
    """List past grading sessions newest-first."""
    repository = await _get_repository(request)
    return [
        HistoryItem(
            id=session.id,
            created_at=session.created_at,
            total_score=session.total_score,
        )
        for session in await repository.list_sessions()
    ]


def _document_reference(document: DocumentRecord | None) -> DocumentReference | None:
    """Map a stored document to its public reference, or ``None``."""
    if document is None:
        return None
    return DocumentReference(
        id=document.id,
        kind=document.kind,
        files=[
            FileReference(
                position=stored_file.position + 1,
                original_filename=stored_file.original_filename,
            )
            for stored_file in document.files
        ],
    )


def _history_record(session: SessionRecord) -> HistoryRecord:
    """Map a stored session to the public history record."""
    return HistoryRecord(
        id=session.id,
        created_at=session.created_at,
        response_document=_document_reference(session.response_document),
        statement_document=_document_reference(session.statement_document),
        answer_key_document=_document_reference(session.answer_key_document),
        questions=[
            HistoryQuestion(
                label=question.label,
                text=question.text,
                response_section=question.response_section,
                answer_key_section=question.answer_key_section,
            )
            for question in session.questions
        ],
        results=session.results,
    )


@router.get("/history/{record_id}", response_model=HistoryRecord)
async def get_history(record_id: int, request: Request) -> HistoryRecord:
    """Return one full grading session, or 404 for an unknown id."""
    repository = await _get_repository(request)
    session = await repository.get_session(record_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    return _history_record(session)


@router.get("/history/{record_id}/export")
async def export_record(
    record_id: int,
    request: Request,
    format: Literal["pdf", "md"],
) -> Response:
    """Stream a PDF or Markdown report for one grading session."""
    repository = await _get_repository(request)
    session = await repository.get_session(record_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")

    results_by_label = {result.label: result for result in session.results}
    question_inputs = [
        QuestionInput(
            label=record.label,
            statement=record.text,
            response_section=record.response_section,
            answer_key_section=record.answer_key_section,
            max_score=results_by_label[record.label].max_score,
            enunciado=record.enunciado,
        )
        for record in session.questions
    ]
    result = EvaluationResult(
        questions=session.results,
        total_score=sum(question_result.score for question_result in session.results),
        total_max_score=sum(question_result.max_score for question_result in session.results),
    )
    content = build_report_content(questions=question_inputs, result=result)

    if format == "pdf":
        return Response(content=render_pdf(content), media_type="application/pdf")
    return Response(content=render_markdown(content), media_type="text/markdown")
