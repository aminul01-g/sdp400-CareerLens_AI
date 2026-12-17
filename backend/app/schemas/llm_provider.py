"""Request and response schemas for user LLM provider configurations.

The one rule that shapes this file: **no response schema carries an API key.**
A create/update/test request necessarily receives one — that is the point of
the feature — so those fields are marked ``writeOnly`` in the published
OpenAPI schema, and the read models expose only ``has_api_key`` and a static
mask. There is no field anywhere here from which the stored credential, or
any part of it, could be reconstructed by a client.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

#: A provider API key, on a write-only field. ``writeOnly`` is honest OpenAPI:
#: it tells every client and generated SDK that this value flows one way.
WriteOnlyKey = Annotated[
    str,
    Field(
        default="",
        max_length=512,
        description="The provider API key. Write-only: it is never returned.",
        json_schema_extra={"writeOnly": True},
    ),
]

WriteOnlyOptionalKey = Annotated[
    str | None,
    Field(
        default=None,
        max_length=512,
        description=(
            "A replacement provider API key. Omit or leave empty to keep the "
            "stored key. Write-only: it is never returned."
        ),
        json_schema_extra={"writeOnly": True},
    ),
]


class ProviderPresetRead(BaseModel):
    """One selectable provider, with the defaults the UI starts from."""

    key: str
    label: str
    base_url: str
    requires_api_key: bool
    default_model: str
    suggested_models: list[str] = Field(default_factory=list)


class LlmProviderCreateRequest(BaseModel):
    """``POST /api/ai/providers`` — save a new provider connection."""

    model_config = ConfigDict(str_strip_whitespace=True)

    provider_key: str = Field(
        min_length=1,
        max_length=40,
        description="groq, openai, openrouter, together, deepseek, ollama or custom.",
    )
    label: str = Field(
        default="",
        max_length=120,
        description="Your name for this connection. Defaults to the provider's label.",
    )
    base_url: str | None = Field(
        default=None,
        max_length=500,
        description="OpenAI-compatible base URL. Defaults to the provider preset.",
    )
    model: str = Field(min_length=1, max_length=200, description="The model id to call.")
    api_key: WriteOnlyKey = ""
    is_default: bool = False


class LlmProviderUpdateRequest(BaseModel):
    """``PATCH /api/ai/providers/{id}`` — amend a saved connection.

    Every field is optional. An absent or empty ``api_key`` keeps the stored
    credential; set ``clear_api_key`` to remove it (keyless providers only).
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    provider_key: str | None = Field(default=None, min_length=1, max_length=40)
    label: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, min_length=1, max_length=500)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    api_key: WriteOnlyOptionalKey = None
    clear_api_key: bool = False
    is_default: bool | None = None


class LlmProviderTestRequest(BaseModel):
    """``POST /api/ai/providers/test`` — test a configuration before saving it.

    The same shape as create, because the honest test is of the exact values
    that would be saved. Nothing is persisted by a test.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    provider_key: str = Field(min_length=1, max_length=40)
    base_url: str | None = Field(default=None, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key: WriteOnlyKey = ""


class LlmModelListRequest(BaseModel):
    """``POST /api/ai/providers/list-models`` — discover a provider's models."""

    model_config = ConfigDict(str_strip_whitespace=True)

    provider_key: str = Field(min_length=1, max_length=40)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: WriteOnlyKey = ""


class LlmProviderRead(BaseModel):
    """One saved connection, as the API is allowed to describe it."""

    id: int
    provider_key: str
    label: str
    base_url: str
    model: str
    has_api_key: bool
    #: A static mask, present only so the UI can show "a key is stored"
    #: without implying it can show the key. Never derived from the key.
    api_key_masked: str = ""
    is_default: bool
    last_test_status: str | None = None
    last_test_message: str | None = None
    last_tested_at: str | None = None
    created_at: str
    updated_at: str


class LlmProviderTestRead(BaseModel):
    """The result of testing one configuration. Data, not an error envelope:
    a failed connection test is an expected outcome the UI renders inline."""

    ok: bool
    #: ok | authentication_failed | rate_limited | model_not_found |
    #: unreachable | invalid_request | provider_error
    status: str
    message: str
    provider_key: str
    model: str
    latency_ms: int | None = None
    models_available: int | None = None
    model_listed: bool | None = None


class LlmModelListRead(BaseModel):
    """Model ids a provider advertised, capped by the server."""

    ok: bool
    status: str
    message: str
    provider_key: str
    models: list[str] = Field(default_factory=list)
