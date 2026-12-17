"""User-supplied LLM provider configurations: presets, CRUD, resolution, tests.

Resolution order for one user's AI request is deliberately boring:

1. the user's saved **default** provider configuration (key decrypted in
   memory at this moment, never logged, never returned), else
2. the deployment's environment provider (``GROQ_*``, falling back to the
   legacy ``LLM_*``), exactly as the application behaved before this feature.

Step 2 is what keeps existing deployments working unchanged the day this
ships: a deployment with ``GROQ_API_KEY`` set and no saved configurations
behaves identically to before, and a user who saves a configuration overrides
the deployment default for their own requests only.

Connection testing lives here too, on top of the one HTTP client in
``app.ml.groq``. A test result is data (``ok`` plus a sanitised status), not
an exception: the provider's own words never reach the client, because a
provider error body can echo the request — credentials included.
"""

from __future__ import annotations

import ipaddress
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.credentials import (
    CredentialDecryptionError,
    decrypt_api_key,
    encrypt_api_key,
)
from app.core.exceptions import NotFoundError, UnprocessableError
from app.ml import groq
from app.models.llm_provider import PROVIDER_KEYS, LlmProviderConfig
from app.models.user import User
from app.schemas.llm_provider import (
    LlmModelListRead,
    LlmProviderCreateRequest,
    LlmProviderRead,
    LlmProviderTestRead,
    LlmProviderUpdateRequest,
    ProviderPresetRead,
)
from app.services import audit_service

logger = logging.getLogger("app.services.llm_provider")

#: Seconds a connection test may take. Shorter than a generation timeout: a
#: test the user is watching should fail loudly rather than spin.
TEST_TIMEOUT_SECONDS = 20

#: Cap on model ids returned by the discovery endpoint.
MAX_DISCOVERED_MODELS = 200


# --------------------------------------------------------------------------- #
# Presets
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ProviderPreset:
    """One selectable provider and the defaults the UI starts from."""

    key: str
    label: str
    base_url: str
    requires_api_key: bool
    default_model: str
    suggested_models: tuple[str, ...] = ()
    #: Whether to try the provider's strict JSON-schema mode first. Providers
    #: that do not offer it go straight to the schema-in-prompt fallback in
    #: groq_service, which every provider is tried against before failing.
    supports_structured_outputs: bool = True


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "groq": ProviderPreset(
        key="groq",
        label="Groq",
        base_url="https://api.groq.com/openai/v1",
        requires_api_key=True,
        default_model="openai/gpt-oss-120b",
        # Verified against the live GET /models listing for a Groq account;
        # "Fetch models" in the UI remains the source of truth per key.
        suggested_models=(
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
        ),
    ),
    "openai": ProviderPreset(
        key="openai",
        label="OpenAI",
        base_url="https://api.openai.com/v1",
        requires_api_key=True,
        default_model="gpt-4o-mini",
        suggested_models=("gpt-4o-mini", "gpt-4o", "gpt-5-mini", "gpt-5"),
    ),
    "openrouter": ProviderPreset(
        key="openrouter",
        label="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        requires_api_key=True,
        default_model="openai/gpt-4o-mini",
        suggested_models=(
            "openai/gpt-4o-mini",
            "meta-llama/llama-3.3-70b-instruct",
            "google/gemini-2.5-flash",
            "deepseek/deepseek-chat-v3-0324",
        ),
    ),
    "together": ProviderPreset(
        key="together",
        label="Together AI",
        base_url="https://api.together.xyz/v1",
        requires_api_key=True,
        default_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        suggested_models=(
            "meta-llama/Llama-3.3-70B-Instruct-Turbo",
            "mistralai/Mistral-7B-Instruct-v0.3",
        ),
        supports_structured_outputs=False,
    ),
    "deepseek": ProviderPreset(
        key="deepseek",
        label="DeepSeek",
        base_url="https://api.deepseek.com/v1",
        requires_api_key=True,
        default_model="deepseek-chat",
        suggested_models=("deepseek-chat", "deepseek-reasoner"),
        supports_structured_outputs=False,
    ),
    "ollama": ProviderPreset(
        key="ollama",
        label="Ollama (local)",
        base_url="http://localhost:11434/v1",
        requires_api_key=False,
        default_model="llama3.1",
        suggested_models=("llama3.1", "mistral", "qwen2.5"),
        supports_structured_outputs=False,
    ),
    "custom": ProviderPreset(
        key="custom",
        label="Custom (OpenAI-compatible)",
        base_url="https://api.openai.com/v1",
        requires_api_key=False,
        default_model="gpt-4o-mini",
        suggested_models=(),
    ),
}

#: Known cloud metadata addresses. Link-local space is refused wholesale
#: below; these are named anyway because two of them are not link-local.
_METADATA_HOSTS = frozenset({"169.254.169.254", "100.100.100.200", "fd00:ec2::254"})


def list_presets() -> list[ProviderPresetRead]:
    """Every selectable provider, in display order."""
    return [
        ProviderPresetRead(
            key=preset.key,
            label=preset.label,
            base_url=preset.base_url,
            requires_api_key=preset.requires_api_key,
            default_model=preset.default_model,
            suggested_models=list(preset.suggested_models),
        )
        for preset in PROVIDER_PRESETS.values()
    ]


def _require_preset(provider_key: str) -> ProviderPreset:
    preset = PROVIDER_PRESETS.get((provider_key or "").strip().lower())
    if preset is None:
        raise UnprocessableError(
            "Choose a supported provider.",
            code="invalid_provider_config",
            errors=[
                {
                    "field": "provider_key",
                    "message": (
                        "provider_key must be one of: " + ", ".join(PROVIDER_KEYS)
                    ),
                }
            ],
        )
    return preset


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def _invalid(field_name: str, message: str) -> UnprocessableError:
    return UnprocessableError(
        "That provider configuration is not valid.",
        code="invalid_provider_config",
        errors=[{"field": field_name, "message": message}],
    )


def validate_base_url(raw_url: str, provider_key: str) -> str:
    """Normalise and validate a provider base URL.

    Rules, in the order a person debugging a form needs them:

    * a pasted ``.../chat/completions`` or ``.../models`` URL is trimmed back
      to the base, because that is the single most common paste;
    * HTTPS is required, except plain HTTP to a local model server
      (``localhost``, a loopback or private address) — a key sent in
      cleartext to a public host would be a credential leak by design;
    * credentials, query strings and fragments in the URL are refused;
    * link-local, reserved, multicast and known cloud-metadata addresses are
      refused always, so the test endpoint cannot be aimed at the instance
      metadata service. Hostnames are checked again at request time in
      ``app.ml.groq`` after DNS resolution, and HTTP redirects are refused, so
      a hostname that later resolves inward cannot bypass this check.
    """
    value = (raw_url or "").strip()
    for suffix in ("/chat/completions", "/models"):
        if value.lower().endswith(suffix):
            value = value[: -len(suffix)]
            break
    value = value.rstrip("/")

    if not value or any(char.isspace() for char in value):
        raise _invalid("base_url", "Enter the provider's base URL, e.g. https://api.groq.com/openai/v1.")

    try:
        parsed = urlparse(value)
        port = parsed.port
    except ValueError:
        raise _invalid("base_url", "That base URL is not valid.") from None

    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise _invalid(
            "base_url",
            "Enter a full base URL starting with https:// (http:// is allowed "
            "only for a local model server).",
        )
    if parsed.username or parsed.password:
        raise _invalid("base_url", "The base URL must not contain credentials.")
    if parsed.query or parsed.fragment:
        raise _invalid("base_url", "The base URL must not contain a query string or fragment.")

    hostname = parsed.hostname.lower()
    if hostname in _METADATA_HOSTS:
        raise _invalid("base_url", "That address is not allowed.")

    local_http = False
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None:
        if not address.is_loopback and (
            address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise _invalid("base_url", "That address is not allowed.")
        local_http = address.is_loopback or address.is_private
    elif hostname == "localhost":
        if parsed.scheme != "http":
            raise _invalid(
                "base_url",
                "A local model server is reached over http://localhost, not https://.",
            )
        local_http = True

    if parsed.scheme == "http" and not local_http:
        raise _invalid(
            "base_url",
            "Use https:// for a remote provider. Plain http:// is allowed only "
            "for a local model server (localhost or a private address).",
        )
    if parsed.scheme == "https" and address is not None and local_http:
        raise _invalid(
            "base_url",
            "A local model server is reached over http://, not https://.",
        )

    host_display = f"[{hostname}]" if ":" in hostname else hostname
    netloc = host_display + (f":{port}" if port else "")
    return f"{parsed.scheme}://{netloc}{parsed.path.rstrip('/')}"


def _validate_model(model: str) -> str:
    value = (model or "").strip()
    if not value:
        raise _invalid("model", "Enter the model id to use.")
    if any(char.isspace() for char in value):
        raise _invalid("model", "A model id cannot contain spaces.")
    return value


def _validate_key_requirement(preset: ProviderPreset, api_key: str) -> None:
    if preset.requires_api_key and not (api_key or "").strip():
        raise _invalid(
            "api_key", f"An API key is required for {preset.label}."
        )


# --------------------------------------------------------------------------- #
# Resolution: which provider answers for this user right now
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ResolvedProvider:
    """Everything a provider call needs, and nothing a response may show.

    ``api_key`` is the decrypted credential, held only for the duration of a
    request. It is excluded from ``repr`` so a stray log of this object
    cannot become a credential leak.
    """

    provider_key: str
    label: str
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    requires_api_key: bool = True
    supports_structured_outputs: bool = True
    timeout_seconds: int = 45
    max_retries: int = 1
    source: str = "environment"  # "user" | "environment"
    config_id: int | None = None

    @property
    def is_usable(self) -> bool:
        if not self.model.strip() or not self.base_url.strip():
            return False
        return bool(self.api_key.strip()) or not self.requires_api_key

    @property
    def generated_by(self) -> str:
        """The ``provider:model`` label stored with generated artefacts.

        Capped at 80 characters because that is the width of the
        ``generated_by`` column a roadmap stores it in.
        """
        return f"{self.provider_key}:{self.model.strip()}"[:80]


def provider_from_settings(settings: Settings | None = None) -> ResolvedProvider | None:
    """The environment provider as a resolved provider, or ``None`` if off.

    This is the pre-existing behaviour, unchanged: ``GROQ_*`` first, legacy
    ``LLM_*`` as the key fallback (see ``Settings.provider_*``).
    """
    resolved = settings or get_settings()
    if not resolved.groq_is_configured:
        return None
    preset = PROVIDER_PRESETS.get(resolved.configured_provider_key)
    return ResolvedProvider(
        provider_key=resolved.configured_provider_key,
        label=preset.label if preset else resolved.configured_provider_key,
        base_url=resolved.provider_base_url,
        model=resolved.provider_model,
        api_key=resolved.provider_api_key,
        requires_api_key=True,
        supports_structured_outputs=not preset or preset.supports_structured_outputs,
        timeout_seconds=resolved.provider_timeout_seconds,
        max_retries=resolved.groq_max_retries,
        source="environment",
    )


def _decrypt_config_key(config: LlmProviderConfig) -> str:
    try:
        return decrypt_api_key(config.api_key_encrypted or "")
    except CredentialDecryptionError as exc:
        logger.error(
            "Stored provider credential unreadable for config %s", config.id,
            extra={"kind": "ai"},
        )
        raise UnprocessableError(
            str(exc), code="provider_credential_unreadable"
        ) from exc


def resolve_provider(
    db: Session | None = None,
    user: User | None = None,
    settings: Settings | None = None,
) -> ResolvedProvider | None:
    """The provider that should answer for ``user`` right now.

    The user's saved default wins; the environment provider is the fallback.
    Returns ``None`` when neither is configured — the AI layer is then off,
    exactly as it was before user configurations existed.
    """
    resolved_settings = settings or get_settings()
    if db is not None and user is not None:
        config = db.scalar(
            select(LlmProviderConfig).where(
                LlmProviderConfig.user_id == user.id,
                LlmProviderConfig.is_default.is_(True),
            )
        )
        if config is not None:
            preset = PROVIDER_PRESETS.get(config.provider_key)
            api_key = _decrypt_config_key(config)
            if preset is not None and preset.requires_api_key and not api_key.strip():
                logger.error(
                    "Default provider config %s has no stored key", config.id,
                    extra={"kind": "ai"},
                )
                raise UnprocessableError(
                    "The saved provider configuration has no API key. "
                    "Re-enter it in LLM settings.",
                    code="provider_credential_unreadable",
                )
            return ResolvedProvider(
                provider_key=config.provider_key,
                label=config.label,
                base_url=config.base_url,
                model=config.model,
                api_key=api_key,
                requires_api_key=preset.requires_api_key if preset else True,
                supports_structured_outputs=(
                    preset.supports_structured_outputs if preset else True
                ),
                timeout_seconds=resolved_settings.provider_timeout_seconds,
                max_retries=resolved_settings.groq_max_retries,
                source="user",
                config_id=config.id,
            )
    return provider_from_settings(resolved_settings)


def provider_status_for(
    db: Session | None = None,
    user: User | None = None,
    settings: Settings | None = None,
) -> dict[str, object]:
    """What ``GET /api/ai/status`` may say: availability, model, provider, source."""
    resolved = resolve_provider(db, user, settings)
    if resolved is None or not resolved.is_usable:
        return {"enabled": False, "model": "", "provider_key": "", "source": "none"}
    return {
        "enabled": True,
        "model": resolved.model,
        "provider_key": resolved.provider_key,
        "source": resolved.source,
    }


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
def to_read(config: LlmProviderConfig) -> LlmProviderRead:
    """The API view of one configuration. The credential is never in it."""
    return LlmProviderRead(
        id=config.id,
        provider_key=config.provider_key,
        label=config.label,
        base_url=config.base_url,
        model=config.model,
        has_api_key=config.has_api_key,
        api_key_masked="••••••••" if config.has_api_key else "",
        is_default=config.is_default,
        last_test_status=config.last_test_status,
        last_test_message=config.last_test_message,
        last_tested_at=config.last_tested_at.isoformat() if config.last_tested_at else None,
        created_at=config.created_at.isoformat(),
        updated_at=config.updated_at.isoformat(),
    )


def _require_config(db: Session, user: User, config_id: int) -> LlmProviderConfig:
    """One configuration, scoped by owner in the query (another user's is 404)."""
    config = db.scalar(
        select(LlmProviderConfig).where(
            LlmProviderConfig.id == config_id,
            LlmProviderConfig.user_id == user.id,
        )
    )
    if config is None:
        raise NotFoundError("That provider configuration does not exist.")
    return config


def _clear_default(db: Session, user: User, exclude_id: int | None = None) -> None:
    stmt = (
        update(LlmProviderConfig)
        .where(
            LlmProviderConfig.user_id == user.id,
            LlmProviderConfig.is_default.is_(True),
        )
        .values(is_default=False)
    )
    if exclude_id is not None:
        stmt = stmt.where(LlmProviderConfig.id != exclude_id)
    db.execute(stmt)
    db.flush()


def _audit_snapshot(config: LlmProviderConfig) -> dict[str, object]:
    """The audit payload for a configuration change. No credential, ever."""
    return {
        "provider_key": config.provider_key,
        "label": config.label,
        "base_url": config.base_url,
        "model": config.model,
        "has_api_key": config.has_api_key,
        "is_default": config.is_default,
    }


def list_providers(db: Session, user: User) -> list[LlmProviderConfig]:
    """The user's configurations, default first, then oldest first."""
    return list(
        db.scalars(
            select(LlmProviderConfig)
            .where(LlmProviderConfig.user_id == user.id)
            .order_by(
                LlmProviderConfig.is_default.desc(),
                LlmProviderConfig.created_at.asc(),
                LlmProviderConfig.id.asc(),
            )
        ).all()
    )


def get_provider(db: Session, user: User, config_id: int) -> LlmProviderConfig:
    return _require_config(db, user, config_id)


def create_provider(
    db: Session, user: User, request: LlmProviderCreateRequest
) -> LlmProviderConfig:
    """Save a new connection. The first one a user saves becomes the default."""
    preset = _require_preset(request.provider_key)
    base_url = validate_base_url(request.base_url or preset.base_url, preset.key)
    model = _validate_model(request.model)
    _validate_key_requirement(preset, request.api_key)

    existing = db.scalar(
        select(func.count()).select_from(LlmProviderConfig).where(
            LlmProviderConfig.user_id == user.id
        )
    )
    is_default = bool(request.is_default or not existing)
    if is_default:
        _clear_default(db, user)

    config = LlmProviderConfig(
        user_id=user.id,
        provider_key=preset.key,
        label=request.label.strip() or preset.label,
        base_url=base_url,
        model=model,
        api_key_encrypted=encrypt_api_key((request.api_key or "").strip()),
        is_default=is_default,
    )
    db.add(config)
    db.flush()
    audit_service.record(
        db,
        action="llm_provider.created",
        entity_type="llm_provider",
        entity_id=config.id,
        summary=f"Saved a {preset.label} provider configuration ({model})",
        actor=user,
        changes=_audit_snapshot(config),
    )
    db.commit()
    db.refresh(config)
    return config


def update_provider(
    db: Session, user: User, config_id: int, request: LlmProviderUpdateRequest
) -> LlmProviderConfig:
    """Amend a saved connection. An empty ``api_key`` keeps the stored key."""
    config = _require_config(db, user, config_id)
    provided = request.model_fields_set

    preset = PROVIDER_PRESETS.get(config.provider_key)
    if "provider_key" in provided and request.provider_key is not None:
        new_preset = _require_preset(request.provider_key)
        if new_preset.key != config.provider_key:
            # A new provider means the old endpoint and model no longer
            # describe it, unless the caller supplied replacements.
            if "base_url" not in provided:
                config.base_url = new_preset.base_url
            if "model" not in provided:
                config.model = new_preset.default_model
            config.provider_key = new_preset.key
        preset = new_preset
    assert preset is not None

    if "label" in provided and request.label is not None:
        config.label = request.label.strip() or preset.label
    if "base_url" in provided and request.base_url is not None:
        config.base_url = validate_base_url(request.base_url, preset.key)
    if "model" in provided and request.model is not None:
        config.model = _validate_model(request.model)

    new_key = (request.api_key or "").strip() if "api_key" in provided else ""
    if request.clear_api_key:
        if preset.requires_api_key:
            raise _invalid(
                "api_key", f"{preset.label} requires an API key and cannot be keyless."
            )
        config.api_key_encrypted = ""
    elif new_key:
        config.api_key_encrypted = encrypt_api_key(new_key)

    if preset.requires_api_key and not config.has_api_key:
        raise _invalid("api_key", f"An API key is required for {preset.label}.")

    default_changed = False
    if "is_default" in provided and request.is_default is not None:
        if bool(request.is_default) and not config.is_default:
            _clear_default(db, user, exclude_id=config.id)
            config.is_default = True
            default_changed = True
        elif not request.is_default and config.is_default:
            config.is_default = False
            default_changed = True

    db.flush()
    audit_service.record(
        db,
        action=(
            "llm_provider.default_changed"
            if default_changed and provided <= {"is_default"}
            else "llm_provider.updated"
        ),
        entity_type="llm_provider",
        entity_id=config.id,
        summary=f"Updated the {preset.label} provider configuration ({config.model})",
        actor=user,
        changes=_audit_snapshot(config),
    )
    db.commit()
    db.refresh(config)
    return config


def set_default_provider(
    db: Session, user: User, config_id: int
) -> LlmProviderConfig:
    """Make one saved connection the user's default."""
    config = _require_config(db, user, config_id)
    if not config.is_default:
        _clear_default(db, user, exclude_id=config.id)
        config.is_default = True
        db.flush()
        audit_service.record(
            db,
            action="llm_provider.default_changed",
            entity_type="llm_provider",
            entity_id=config.id,
            summary=f"Made {config.label} ({config.model}) the default provider",
            actor=user,
            changes=_audit_snapshot(config),
        )
        db.commit()
        db.refresh(config)
    return config


def delete_provider(db: Session, user: User, config_id: int) -> None:
    """Remove a connection. Deleting the default promotes the oldest remaining."""
    config = _require_config(db, user, config_id)
    snapshot = _audit_snapshot(config)
    was_default = config.is_default
    label = config.label
    db.delete(config)
    db.flush()
    if was_default:
        remaining = db.scalar(
            select(LlmProviderConfig)
            .where(LlmProviderConfig.user_id == user.id)
            .order_by(LlmProviderConfig.created_at.asc(), LlmProviderConfig.id.asc())
            .limit(1)
        )
        if remaining is not None:
            remaining.is_default = True
            db.flush()
    audit_service.record(
        db,
        action="llm_provider.deleted",
        entity_type="llm_provider",
        entity_id=config_id,
        summary=f"Deleted the provider configuration {label}",
        actor=user,
        changes=snapshot,
    )
    db.commit()


# --------------------------------------------------------------------------- #
# Connection testing and model discovery
# --------------------------------------------------------------------------- #
def _failure_status(exc: Exception) -> tuple[str, str]:
    """Map a provider failure onto a test status and a user-safe message."""
    if isinstance(exc, groq.GroqEndpointError):
        return (
            "invalid_request",
            "That endpoint is not allowed or redirected the request. "
            "Use a public https:// address or a local http:// model server.",
        )
    if isinstance(exc, groq.GroqAuthenticationError):
        return (
            "authentication_failed",
            "The provider rejected the API key. Check the key and try again.",
        )
    if isinstance(exc, groq.GroqRateLimitedError):
        return (
            "rate_limited",
            "The provider is rate limiting this key. Wait a moment and try again.",
        )
    if isinstance(exc, groq.GroqTimeoutError):
        return (
            "unreachable",
            "The provider did not answer in time. Check the base URL and try again.",
        )
    if isinstance(exc, groq.GroqUnavailableError):
        return (
            "unreachable",
            "The provider could not be reached. Check the base URL and try again.",
        )
    if isinstance(exc, groq.GroqInvalidRequestError):
        return (
            "invalid_request",
            "The provider rejected the request. Check the base URL and model id.",
        )
    if isinstance(exc, groq.GroqInvalidResponseError):
        return (
            "provider_error",
            "The provider answered, but its response could not be read. "
            "Is this an OpenAI-compatible endpoint?",
        )
    return ("provider_error", "The provider could not be reached. Please try again.")


def _test_result(
    *,
    preset: ProviderPreset,
    model: str,
    ok: bool,
    status: str,
    message: str,
    started: float,
    models_available: int | None = None,
    model_listed: bool | None = None,
) -> LlmProviderTestRead:
    return LlmProviderTestRead(
        ok=ok,
        status=status,
        message=message,
        provider_key=preset.key,
        model=model,
        latency_ms=int((time.perf_counter() - started) * 1000),
        models_available=models_available,
        model_listed=model_listed,
    )


def run_connection_test(
    *,
    provider_key: str,
    base_url: str | None,
    model: str,
    api_key: str,
) -> LlmProviderTestRead:
    """Test one configuration without saving it.

    Two steps, because each proves something the other cannot: ``GET /models``
    proves the endpoint is there and the credential is accepted, and a tiny
    chat completion proves the named model actually answers. A provider can
    pass the first and fail the second.
    """
    preset = _require_preset(provider_key)
    resolved_url = validate_base_url(base_url or preset.base_url, preset.key)
    resolved_model = _validate_model(model)
    _validate_key_requirement(preset, api_key)
    started = time.perf_counter()

    try:
        models = groq.list_models(
            api_key=(api_key or "").strip(),
            base_url=resolved_url,
            timeout=TEST_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # mapped below; provider text never surfaces
        if not isinstance(exc, groq.GroqError):
            raise
        status, message = _failure_status(exc)
        logger.warning(
            "Provider test (models) failed for %s: %s",
            preset.key, type(exc).__name__, extra={"kind": "ai"},
        )
        return _test_result(
            preset=preset, model=resolved_model, ok=False, status=status,
            message=message, started=started,
        )

    models_available = len(models)
    model_listed: bool | None = None
    if models:
        model_listed = resolved_model in models
        if not model_listed:
            return _test_result(
                preset=preset, model=resolved_model, ok=False,
                status="model_not_found",
                message=(
                    f"Connected to {preset.label}, but it does not advertise "
                    f"the model '{resolved_model}'. Check the model id, or "
                    "fetch the model list and pick one."
                ),
                started=started,
                models_available=models_available,
                model_listed=False,
            )

    try:
        groq.complete(
            [{"role": "user", "content": "Reply with OK."}],
            api_key=(api_key or "").strip(),
            requires_api_key=preset.requires_api_key,
            model=resolved_model,
            base_url=resolved_url,
            timeout=TEST_TIMEOUT_SECONDS,
            max_retries=0,
            temperature=0.0,
            max_completion_tokens=64,
        )
    except Exception as exc:
        if not isinstance(exc, groq.GroqError):
            raise
        status, message = _failure_status(exc)
        logger.warning(
            "Provider test (chat) failed for %s: %s",
            preset.key, type(exc).__name__, extra={"kind": "ai"},
        )
        return _test_result(
            preset=preset, model=resolved_model, ok=False, status=status,
            message=message, started=started,
            models_available=models_available, model_listed=model_listed,
        )

    return _test_result(
        preset=preset, model=resolved_model, ok=True, status="ok",
        message=f"Connected to {preset.label}. The model answered a test prompt.",
        started=started,
        models_available=models_available,
        model_listed=model_listed,
    )


def test_saved_provider(
    db: Session, user: User, config_id: int
) -> LlmProviderTestRead:
    """Test a saved configuration and record the outcome on it."""
    config = _require_config(db, user, config_id)
    preset = _require_preset(config.provider_key)
    started = time.perf_counter()
    try:
        api_key = _decrypt_config_key(config)
    except UnprocessableError as exc:
        result = _test_result(
            preset=preset, model=config.model, ok=False,
            status="credential_unreadable", message=exc.message, started=started,
        )
    else:
        result = run_connection_test(
            provider_key=config.provider_key,
            base_url=config.base_url,
            model=config.model,
            api_key=api_key,
        )
    config.last_test_status = "ok" if result.ok else "failed"
    config.last_test_message = result.message[:300]
    config.last_tested_at = datetime.now(UTC)
    db.commit()
    db.refresh(config)
    return result


def discover_models(
    *, provider_key: str, base_url: str | None, api_key: str
) -> LlmModelListRead:
    """The model ids one endpoint advertises. A failure is data, not an error."""
    preset = _require_preset(provider_key)
    resolved_url = validate_base_url(base_url or preset.base_url, preset.key)
    _validate_key_requirement(preset, api_key)
    try:
        models = groq.list_models(
            api_key=(api_key or "").strip(),
            base_url=resolved_url,
            timeout=TEST_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        if not isinstance(exc, groq.GroqError):
            raise
        status, message = _failure_status(exc)
        return LlmModelListRead(
            ok=False, status=status, message=message, provider_key=preset.key
        )
    deduped = list(dict.fromkeys(models))[:MAX_DISCOVERED_MODELS]
    return LlmModelListRead(
        ok=True,
        status="ok",
        message=f"{preset.label} advertised {len(deduped)} model(s).",
        provider_key=preset.key,
        models=deduped,
    )


def discover_saved_models(db: Session, user: User, config_id: int) -> LlmModelListRead:
    """Model discovery for a saved configuration, using its stored key."""
    config = _require_config(db, user, config_id)
    preset = _require_preset(config.provider_key)
    try:
        api_key = _decrypt_config_key(config)
    except UnprocessableError as exc:
        return LlmModelListRead(
            ok=False,
            status="credential_unreadable",
            message=exc.message,
            provider_key=preset.key,
        )
    return discover_models(
        provider_key=config.provider_key,
        base_url=config.base_url,
        api_key=api_key,
    )
