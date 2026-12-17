"""The one service every AI feature goes through.

============================  ==========================================
Constraint                    Enforcement
============================  ==========================================
One call site                 Every model call in the application is made
                               from this module. A feature that wanted its
                               own HTTP client would have to bypass this
                               file, and the compliance script checks that
                               it does not
Optional by construction      With no API key, :func:`require_provider`
                               raises a 503 and the caller never reaches the
                               provider. The core features — CV processing,
                               matching, gap analysis — never call this
                               module at all
Validated before it is used   A structured answer is parsed into a Pydantic
                               model before it is displayed or written to
                               the database. A shape the application did not
                               ask for is refused, not coerced
Provider text stays internal  Every provider failure is mapped onto one of
                               the application's own error types. The
                               provider's message, its body and its
                               credential never reach the client
============================  ==========================================
"""

from __future__ import annotations

import json
import logging
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.exceptions import (
    FeatureDisabledError,
    TooManyRequestsError,
    UnprocessableError,
    UpstreamError,
)
from app.ml import groq
from app.schemas.llm import to_groq_schema
from app.services.llm_provider_service import (
    ResolvedProvider,
    provider_from_settings,
)

logger = logging.getLogger("app.services.groq")

ModelT = TypeVar("ModelT", bound=BaseModel)

#: The name the provider shows in its own logs for a structured request.
DEFAULT_SCHEMA_NAME = "careerlens_response"


def ai_is_available(
    settings: Settings | None = None, provider: ResolvedProvider | None = None
) -> bool:
    """Whether the AI layer is configured and can be used."""
    if provider is not None:
        return provider.is_usable
    return provider_from_settings(settings) is not None


def require_provider(
    settings: Settings | None = None, provider: ResolvedProvider | None = None
) -> ResolvedProvider:
    """Return the provider to use, or refuse if none is usable.

    The refusal is a 503 with the same ``feature_disabled`` code the
    application already uses for the optional learning path, so the frontend
    has one "no AI" path rather than two. A caller that resolved a per-user
    provider passes it in; everyone else gets the deployment's environment
    provider, which is the pre-existing behaviour.
    """
    resolved = provider or provider_from_settings(settings)
    if resolved is None or not resolved.is_usable:
        raise FeatureDisabledError(
            "The AI assistant is not enabled. Everything else in CareerLens — "
            "CV analysis, career matching and skill-gap analysis — works "
            "without it. Add your own provider in LLM settings, or set "
            "GROQ_API_KEY on this deployment."
        )
    return resolved


def _translate(exc: Exception) -> Exception:
    """Map a provider failure onto the application's own error type.

    Nothing from the provider survives this function except the fact that
    something went wrong and, for a rate limit, how long to wait.
    """
    if isinstance(exc, groq.GroqRateLimitedError):
        return TooManyRequestsError(
            "The AI service is busy right now. Please wait a moment and try again.",
            retry_after=30,
        )
    if isinstance(exc, groq.GroqInvalidRequestError):
        # A schema the provider refused is our fault, not the caller's, so it
        # is reported as a server-side problem rather than a bad request.
        logger.error("AI provider rejected a request as invalid", extra={"kind": "ai"})
        return UpstreamError(
            "The AI service could not process that request. Please try again."
        )
    if isinstance(exc, groq.GroqAuthenticationError):
        logger.error("AI provider rejected the configured credential", extra={"kind": "ai"})
        return UpstreamError(
            "The AI service is not configured correctly on this deployment. "
            "Please try again later."
        )
    if isinstance(exc, groq.GroqInvalidResponseError):
        logger.warning("AI provider returned an unusable response", extra={"kind": "ai"})
        return UnprocessableError(
            "The AI service returned an answer this application could not read. "
            "Please try again."
        )
    if isinstance(exc, groq.GroqConfigError):
        return FeatureDisabledError(
            "The AI assistant is not enabled on this deployment. Everything else "
            "in CareerLens works without it."
        )
    if isinstance(exc, groq.GroqError):
        logger.warning("AI provider unavailable: %s", type(exc).__name__, extra={"kind": "ai"})
        return UpstreamError()
    return UpstreamError()


def run_chat(
    messages: list[dict[str, str]],
    *,
    settings: Settings | None = None,
    provider: ResolvedProvider | None = None,
    temperature: float = 0.6,
    reasoning_effort: str = "medium",
    max_completion_tokens: int = 3000,
) -> str:
    """Ask the provider for prose and return it.

    Used by the career mentor, where the answer is a human-readable
    explanation rather than a document to store.

    The completion budget is generous because the model's reasoning tokens
    come out of the same allowance as the answer: a 2 000-token cap is
    enough for a short reply and too tight for a considered one, and a
    truncated answer ends mid-sentence with no sign that it was cut.
    """
    resolved = require_provider(settings, provider)
    try:
        return groq.complete(
            messages,
            api_key=resolved.api_key,
            requires_api_key=resolved.requires_api_key,
            model=resolved.model,
            base_url=resolved.base_url,
            timeout=resolved.timeout_seconds,
            max_retries=resolved.max_retries,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
            max_completion_tokens=max_completion_tokens,
        )
    except Exception as exc:
        raise _translate(exc) from exc


def run_structured(
    messages: list[dict[str, str]],
    model: type[ModelT],
    *,
    schema_name: str = DEFAULT_SCHEMA_NAME,
    settings: Settings | None = None,
    provider: ResolvedProvider | None = None,
    temperature: float = 0.4,
    reasoning_effort: str = "medium",
    max_completion_tokens: int = 4000,
    attempts: int = 2,
) -> ModelT:
    """Ask the provider for a document and validate it.

    The schema is derived from the Pydantic model, so the two cannot drift:
    a field added to the model is a field the provider is told to produce, and
    a field the provider invents is a field validation rejects.

    A structured answer that does not match the requested shape is retried
    **once**. Two ways of asking, because user-configured providers differ
    here: a provider with strict JSON-schema support is asked that way first
    (the shape is then guaranteed by constrained decoding), and a provider
    without it — or one that refuses the schema request — is asked in plain
    text with the schema written into the prompt and the answer parsed here.
    Either way the Pydantic validation below is the gate, and the retry is
    bounded, so a provider that is consistently wrong costs one extra call
    and then a clean error.
    """
    resolved = require_provider(settings, provider)
    schema = to_groq_schema(model)
    last_failure: Exception | None = None
    plain_messages: list[dict[str, str]] | None = None

    def _plain() -> list[dict[str, str]]:
        nonlocal plain_messages
        if plain_messages is None:
            plain_messages = _with_plain_schema_rule(messages, schema)
        return plain_messages

    for attempt in range(max(1, attempts)):
        use_schema = resolved.supports_structured_outputs and attempt == 0
        try:
            if use_schema:
                raw = groq.complete_json(
                    messages,
                    json_schema=schema,
                    schema_name=schema_name,
                    api_key=resolved.api_key,
                    requires_api_key=resolved.requires_api_key,
                    model=resolved.model,
                    base_url=resolved.base_url,
                    timeout=resolved.timeout_seconds,
                    max_retries=resolved.max_retries,
                    temperature=temperature,
                    reasoning_effort=reasoning_effort,
                    max_completion_tokens=max_completion_tokens,
                )
            else:
                text = groq.complete(
                    _plain(),
                    api_key=resolved.api_key,
                    requires_api_key=resolved.requires_api_key,
                    model=resolved.model,
                    base_url=resolved.base_url,
                    timeout=resolved.timeout_seconds,
                    max_retries=resolved.max_retries,
                    temperature=temperature,
                    reasoning_effort=reasoning_effort,
                    max_completion_tokens=max_completion_tokens,
                )
                raw = _parse_plain_json(text)
        except groq.GroqInvalidRequestError as exc:
            last_failure = exc
            if attempt + 1 < attempts and use_schema:
                # The provider refused strict schema mode. Ask again in plain
                # text with the schema in the prompt rather than failing a
                # feature the provider could otherwise serve.
                continue
            raise _translate(exc) from exc
        except groq.GroqInvalidResponseError as exc:
            last_failure = exc
            if attempt + 1 < attempts:
                continue
            raise _translate(exc) from exc
        except Exception as exc:
            raise _translate(exc) from exc

        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            last_failure = exc
            if attempt + 1 < attempts:
                continue
            # The provider's own error is not shown. What is shown is that the
            # answer did not match the shape the application asked for, which
            # is a truthful description of what happened.
            logger.warning(
                "AI provider response failed validation against %s", model.__name__,
                extra={"kind": "ai"},
            )
            raise UnprocessableError(
                "The AI service returned an answer this application could not read. "
                "Please try again."
            ) from exc

    raise UnprocessableError(
        "The AI service returned an answer this application could not read. "
        "Please try again."
    ) from last_failure


def _with_output_rule(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """The prompt with the output-shape rule appended.

    The rule goes into the *existing* user message rather than a new one,
    because the model is given a single user message throughout and the
    provider's open-weight models do not take a system message.
    """
    from app.ml.prompts import STRUCTURED_OUTPUT_RULE

    if not messages:
        return messages
    first = dict(messages[0])
    first["content"] = f"{first.get('content', '')}\n\n{STRUCTURED_OUTPUT_RULE}"
    return [first, *messages[1:]]


def _with_plain_schema_rule(
    messages: list[dict[str, str]], schema: dict[str, Any]
) -> list[dict[str, str]]:
    """The prompt for a provider without strict JSON-schema mode.

    The schema itself is written into the existing user message, beside the
    output-shape rule. Validation still happens against the Pydantic model,
    so a provider that ignores the schema is caught exactly as surely as one
    whose constrained decoder failed.
    """
    ruled = _with_output_rule(messages)
    if not ruled:
        return ruled
    first = dict(ruled[0])
    first["content"] = (
        f"{first.get('content', '')}\n\n"
        "Respond with ONLY a JSON object (no markdown fences, no commentary) "
        f"matching this JSON Schema exactly:\n{json.dumps(schema)}"
    )
    return [first, *ruled[1:]]


def _parse_plain_json(text: str) -> dict[str, Any]:
    """Parse a plain-text provider answer into a JSON object.

    Lenient about the wrapping a chat model may add — a markdown fence, a
    sentence of preamble, the one-element array the strict decoder was
    observed producing — and nothing else. The result still has to survive
    Pydantic validation against the requested model before it is used.
    """
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(
            line for line in lines if not line.strip().startswith("```")
        ).strip()
    candidates = [cleaned]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    start, end = cleaned.find("["), cleaned.rfind("]")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict):
            parsed = parsed[0]
        if isinstance(parsed, dict):
            return parsed
    raise groq.GroqInvalidResponseError("provider response was not usable JSON")


def generated_by_for(provider: ResolvedProvider | None) -> str:
    """The ``provider:model`` label for a generated artefact."""
    return provider.generated_by if provider is not None else ""


def provider_status(
    settings: Settings | None = None, provider: ResolvedProvider | None = None
) -> dict[str, Any]:
    """What the frontend is allowed to know about the provider.

    Whether the feature is on, which model is answering, and which provider
    it is. Never the key, never the base URL's credentials, never a request.
    """
    resolved = provider or provider_from_settings(settings)
    if resolved is None or not resolved.is_usable:
        return {"enabled": False, "model": "", "provider_key": "", "source": "none"}
    return {
        "enabled": True,
        "model": resolved.model,
        "provider_key": resolved.provider_key,
        "source": resolved.source,
    }
