"""``/api/ai/providers`` — the user's own LLM provider connections.

Every route is scoped to its owner in the query, so another user's
configuration id is a 404 and not a peek. No response in this module carries
an API key: the read model exposes only whether one is stored, and the
``writeOnly`` request fields are the one-way door the key arrives through.

Connection tests and model discovery reach the network, so they carry the
AI rate limit; plain CRUD does not need it.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import CurrentUser, DbSession, rate_limit
from app.schemas.llm_provider import (
    LlmModelListRead,
    LlmModelListRequest,
    LlmProviderCreateRequest,
    LlmProviderRead,
    LlmProviderTestRead,
    LlmProviderTestRequest,
    LlmProviderUpdateRequest,
    ProviderPresetRead,
)
from app.services import llm_provider_service

router = APIRouter(prefix="/ai/providers", tags=["ai"])


@router.get(
    "/presets",
    response_model=list[ProviderPresetRead],
    summary="The LLM providers a user can connect",
)
def presets() -> list[ProviderPresetRead]:
    """Provider presets: labels, default base URLs and suggested models."""
    return llm_provider_service.list_presets()


@router.get(
    "",
    response_model=list[LlmProviderRead],
    summary="List your saved LLM provider configurations",
)
def list_providers(db: DbSession, user: CurrentUser) -> list[LlmProviderRead]:
    """Your configurations, default first."""
    return [llm_provider_service.to_read(c) for c in llm_provider_service.list_providers(db, user)]


@router.post(
    "",
    response_model=LlmProviderRead,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new LLM provider configuration",
    dependencies=[Depends(rate_limit("ai"))],
    responses={422: {"description": "The configuration is not valid."}},
)
def create_provider(
    request: LlmProviderCreateRequest, db: DbSession, user: CurrentUser
) -> LlmProviderRead:
    """Save a provider, base URL, model and (encrypted) API key."""
    config = llm_provider_service.create_provider(db, user, request)
    return llm_provider_service.to_read(config)


@router.post(
    "/test",
    response_model=LlmProviderTestRead,
    summary="Test a provider configuration before saving it",
    dependencies=[Depends(rate_limit("ai"))],
    responses={422: {"description": "The configuration is not valid."}},
)
def test_configuration(
    request: LlmProviderTestRequest, user: CurrentUser
) -> LlmProviderTestRead:
    """Reach the endpoint and ask the model to answer, without saving."""
    return llm_provider_service.run_connection_test(
        provider_key=request.provider_key,
        base_url=request.base_url,
        model=request.model,
        api_key=request.api_key,
    )


@router.post(
    "/list-models",
    response_model=LlmModelListRead,
    summary="List the models a provider endpoint advertises",
    dependencies=[Depends(rate_limit("ai"))],
    responses={422: {"description": "The configuration is not valid."}},
)
def list_models(
    request: LlmModelListRequest, user: CurrentUser
) -> LlmModelListRead:
    """Discover model ids from an unsaved configuration."""
    return llm_provider_service.discover_models(
        provider_key=request.provider_key,
        base_url=request.base_url,
        api_key=request.api_key,
    )


@router.get(
    "/{config_id}",
    response_model=LlmProviderRead,
    summary="One saved provider configuration",
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def get_provider(config_id: int, db: DbSession, user: CurrentUser) -> LlmProviderRead:
    """One configuration. Never carries the API key."""
    return llm_provider_service.to_read(llm_provider_service.get_provider(db, user, config_id))


@router.patch(
    "/{config_id}",
    response_model=LlmProviderRead,
    summary="Update a saved provider configuration",
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def update_provider(
    config_id: int,
    request: LlmProviderUpdateRequest,
    db: DbSession,
    user: CurrentUser,
) -> LlmProviderRead:
    """Amend a configuration. An empty api_key keeps the stored key."""
    config = llm_provider_service.update_provider(db, user, config_id, request)
    return llm_provider_service.to_read(config)


@router.delete(
    "/{config_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved provider configuration",
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def delete_provider(config_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Remove a configuration, deleting its stored credential with it."""
    llm_provider_service.delete_provider(db, user, config_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{config_id}/default",
    response_model=LlmProviderRead,
    summary="Make a configuration the default provider",
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def set_default(config_id: int, db: DbSession, user: CurrentUser) -> LlmProviderRead:
    """The default is the configuration every AI feature uses for this user."""
    config = llm_provider_service.set_default_provider(db, user, config_id)
    return llm_provider_service.to_read(config)


@router.post(
    "/{config_id}/test",
    response_model=LlmProviderTestRead,
    summary="Test a saved provider configuration",
    dependencies=[Depends(rate_limit("ai"))],
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def test_saved(config_id: int, db: DbSession, user: CurrentUser) -> LlmProviderTestRead:
    """Test a saved configuration and record the outcome on it."""
    return llm_provider_service.test_saved_provider(db, user, config_id)


@router.post(
    "/{config_id}/models",
    response_model=LlmModelListRead,
    summary="List the models of a saved configuration",
    dependencies=[Depends(rate_limit("ai"))],
    responses={404: {"description": "No such configuration, or it belongs to somebody else."}},
)
def saved_models(config_id: int, db: DbSession, user: CurrentUser) -> LlmModelListRead:
    """Discover model ids using the stored credential."""
    return llm_provider_service.discover_saved_models(db, user, config_id)
