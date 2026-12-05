"""FastAPI application factory, loopback constants, and upload safety guards."""

from __future__ import annotations

import asyncio
import io
import warnings
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image, UnidentifiedImageError
from starlette.types import ASGIApp, Receive, Scope, Send

from src.api.routes import router
from src.core.config import Settings, get_settings
from src.core.secrets import SecretNotFoundError
from src.core.version import get_version
from src.db.repository import get_db_path
from src.db.storage import MAX_UPLOAD_DIMENSION, DocumentTooLargeError
from src.gateway.client import GatewayClient
from src.gateway.errors import GatewayConfigError, GatewayTransientError
from src.pipeline.evaluator import EvaluationConfigError
from src.pipeline.transcriber import TranscriptionConfigError
from src.vision.preprocessor import PdfRasterizationError

HOST = "127.0.0.1"
PORT = 8000
MAX_BODY_BYTES = 50 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 300.0
ALLOWED_ORIGINS = ["http://127.0.0.1:8501", "http://localhost:8501"]

# Defense in depth: Pillow rejects any image whose pixel count exceeds this
# bound (warning above it, error above twice it) before we ever resize it.
MAX_IMAGE_PIXELS = 50_000_000

if Image.MAX_IMAGE_PIXELS is None:  # pragma: no cover - Pillow sets it by default
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class ImageValidationError(Exception):
    """Raised when an uploaded image is undecodable or exceeds the safety cap."""


def validate_image_dimensions(data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION) -> None:
    """Reject undecodable images and images wider/taller than ``max_dimension``.

    Decompression bombs are surfaced by Pillow as a warning (above
    ``Image.MAX_IMAGE_PIXELS``) or an error (above twice it); both are treated
    as validation failures. PDFs are validated separately by 04-vision's page
    dimension cap.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                width, height = image.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageValidationError("Imagem excede o limite permitido.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageValidationError("Documento inválido ou ilegível.") from exc

    if max(width, height) > max_dimension:
        raise ImageValidationError("Imagem excede o limite permitido.")


class BodySizeLimitMiddleware:
    """Reject requests whose declared body exceeds ``MAX_BODY_BYTES`` with 413."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            for name, value in scope.get("headers", []):
                if name != b"content-length":
                    continue
                try:
                    length = int(value)
                except ValueError:
                    break
                if length > MAX_BODY_BYTES:
                    response = JSONResponse({"detail": "Arquivo muito grande."}, status_code=413)
                    await response(scope, receive, send)
                    return
                break
        await self.app(scope, receive, send)


def _error_response(status_code: int, detail: str) -> JSONResponse:
    """Build a JSON error body with a pt-BR ``detail``."""
    return JSONResponse(status_code=status_code, content={"detail": detail})


async def _config_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map missing/invalid server configuration to 500 without leaking details."""
    return _error_response(500, "Configuração inválida no servidor.")


async def _gateway_transient_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map an exhausted gateway retry to 502."""
    return _error_response(502, "Falha temporária no serviço de IA.")


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map undecodable/oversized documents to 400 with their pt-BR message."""
    return _error_response(400, str(exc) or "Documento inválido ou ilegível.")


def _request_validation_detail(exc: RequestValidationError) -> str:
    """Pick a pt-BR message for the invalid field, defaulting to a generic one."""
    errors = exc.errors()
    locations = {str(part) for error in errors for part in error.get("loc", ())}
    messages = " ".join(str(error.get("msg", "")) for error in errors)
    if "max_score" in locations or "pontuação máxima" in messages:
        return "Informe a pontuação máxima da questão."
    if "format" in locations:
        return "Formato inválido. Use 'pdf' ou 'md'."
    return "Dados da requisição inválidos."


async def _request_validation_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map malformed JSON bodies and parameters to 400 with a pt-BR detail."""
    detail = (
        _request_validation_detail(exc)
        if isinstance(exc, RequestValidationError)
        else "Dados da requisição inválidos."
    )
    return _error_response(400, detail)


async def _timeout_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map a pipeline timeout to 504."""
    return _error_response(504, "Tempo limite excedido.")


def create_app(
    *,
    db_path: Path | None = None,
    gateway_client: GatewayClient | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Build the API app with loopback CORS, upload limits, and error mapping."""
    application = FastAPI(title="UNESP Grader API", version=get_version())
    application.state.settings = settings if settings is not None else get_settings()
    application.state.db_path = db_path if db_path is not None else get_db_path()
    application.state.gateway_client = gateway_client
    application.state.repository = None

    application.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(BodySizeLimitMiddleware)

    for config_error in (
        GatewayConfigError,
        SecretNotFoundError,
        TranscriptionConfigError,
        EvaluationConfigError,
    ):
        application.add_exception_handler(config_error, _config_error_handler)
    application.add_exception_handler(GatewayTransientError, _gateway_transient_handler)
    application.add_exception_handler(RequestValidationError, _request_validation_handler)
    for document_error in (
        ImageValidationError,
        DocumentTooLargeError,
        PdfRasterizationError,
    ):
        application.add_exception_handler(document_error, _validation_error_handler)
    application.add_exception_handler(asyncio.TimeoutError, _timeout_handler)

    application.include_router(router)
    return application


app = create_app()


def run() -> None:
    """Serve the app on the loopback interface only."""
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    run()
