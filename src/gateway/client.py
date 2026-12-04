"""AsyncOpenAI factory wired to the configured managed gateway."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, overload

from openai import APIStatusError, AsyncOpenAI
from pydantic import BaseModel
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from src.core.config import Settings, get_settings
from src.core.secrets import resolve_secret
from src.gateway.errors import GatewayTransientError
from src.gateway.providers import (
    GatewayProvider,
    resolve_base_url,
    resolve_default_headers,
)

GATEWAY_API_KEY_NAME = "gateway_api_key"
TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})


def build_client(settings: Settings | None = None) -> AsyncOpenAI:
    """Build the provider-specific ``AsyncOpenAI`` client.

    ``GatewayConfigError`` and ``SecretNotFoundError`` propagate unchanged so
    construction fails fast when configuration or credentials are missing.
    """
    resolved = settings if settings is not None else get_settings()
    provider = GatewayProvider.parse(resolved.gateway_provider)
    base_url = resolve_base_url(provider, resolved)
    api_key = resolve_secret(GATEWAY_API_KEY_NAME)
    cf_aig_token = api_key if provider is GatewayProvider.CLOUDFLARE else ""
    default_headers = resolve_default_headers(provider, cf_aig_token=cf_aig_token)
    return AsyncOpenAI(
        base_url=base_url,
        api_key=api_key,
        default_headers=default_headers,
        max_retries=0,
    )


def is_retryable(exc: BaseException) -> bool:
    """Return True only for transient gateway status codes."""
    return isinstance(exc, APIStatusError) and exc.status_code in TRANSIENT_STATUS_CODES


async def retry_async[T](
    call: Callable[[], Awaitable[T]],
    *,
    max_retries: int,
    retry_min_wait: float,
    retry_max_wait: float,
) -> T:
    """Run ``call`` with exponential backoff on transient gateway failures.

    Retries are exhausted into ``tenacity.RetryError`` so callers can surface
    the last HTTP status deterministically.
    """
    retryer = AsyncRetrying(
        wait=wait_exponential(
            multiplier=1,
            min=retry_min_wait,
            max=retry_max_wait,
        ),
        stop=stop_after_attempt(max_retries + 1),
        retry=retry_if_exception(is_retryable),
    )
    result: T = await retryer(call)
    return result


def build_response_format(
    supports_structured_outputs: bool,
    response_model: type[BaseModel],
) -> dict[str, Any]:
    """Return the wire ``response_format`` for the endpoint's capabilities."""
    if supports_structured_outputs:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": response_model.__name__,
                "schema": response_model.model_json_schema(),
                "strict": True,
            },
        }
    return {"type": "json_object"}


def parse_structured[TModel: BaseModel](
    content: str,
    response_model: type[TModel],
) -> TModel:
    """Validate raw model content against ``response_model``."""
    return response_model.model_validate_json(content)


class GatewayClient:
    """Single public entry point for gateway completions."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        max_retries: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 30.0,
    ) -> None:
        self._client = build_client(settings)
        self._max_retries = max_retries
        self._retry_min_wait = retry_min_wait
        self._retry_max_wait = retry_max_wait

    @overload
    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str,
        response_model: None = None,
        supports_structured_outputs: bool = False,
    ) -> str: ...

    @overload
    async def complete[TModel: BaseModel](
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str,
        response_model: type[TModel],
        supports_structured_outputs: bool = False,
    ) -> TModel: ...

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str,
        response_model: type[BaseModel] | None = None,
        supports_structured_outputs: bool = False,
    ) -> Any:
        """Send a completion, retrying transient failures.

        Without ``response_model`` the raw message content is returned; with it,
        the capability-aware ``response_format`` is sent and the content is
        validated into the supplied Pydantic model.
        """
        request: dict[str, Any] = {"model": model, "messages": messages}
        if response_model is not None:
            request["response_format"] = build_response_format(
                supports_structured_outputs,
                response_model,
            )

        async def call() -> Any:
            return await self._client.chat.completions.create(**request)

        try:
            completion = await retry_async(
                call,
                max_retries=self._max_retries,
                retry_min_wait=self._retry_min_wait,
                retry_max_wait=self._retry_max_wait,
            )
        except RetryError as exc:
            last_error = exc.last_attempt.exception()
            status_code = last_error.status_code if isinstance(last_error, APIStatusError) else 0
            raise GatewayTransientError(status_code) from exc

        content = completion.choices[0].message.content or ""
        if response_model is None:
            return content
        return parse_structured(content, response_model)
