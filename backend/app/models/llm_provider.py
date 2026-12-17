"""``LlmProviderConfig`` — one LLM provider connection a user has saved.

A user may save several connections (a Groq key for mentoring, an OpenAI key
for job analysis, a local Ollama endpoint) and chooses which one is the
default. The default row is what the AI layer uses for that user's requests;
with no saved row the deployment's environment provider (``GROQ_*``) is used
exactly as before, so existing deployments do not change behaviour.

The API key column holds only AES-256-GCM ciphertext (see
``app.core.credentials``). There is deliberately no code path that puts the
plaintext into a response, a log line, an audit row or a ``repr``.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.user import User

#: The provider keys a saved configuration may use. ``custom`` is an
#: OpenAI-compatible endpoint the user typed in themselves. The matching
#: presets (labels, default base URLs, suggested models) live in
#: ``app.services.llm_provider_service``; this list is the database-level
#: guarantee that no other value can be stored.
PROVIDER_KEYS = (
    "groq",
    "openai",
    "openrouter",
    "together",
    "deepseek",
    "ollama",
    "custom",
)

_PROVIDER_CHECK = (
    "provider_key IN (" + ", ".join(f"'{key}'" for key in PROVIDER_KEYS) + ")"
)


class LlmProviderConfig(Base, TimestampMixin):
    __tablename__ = "llm_provider_config"
    __table_args__ = (
        CheckConstraint(_PROVIDER_CHECK, name="provider_key_allowed"),
        CheckConstraint("length(trim(label)) > 0", name="label_not_blank"),
        CheckConstraint("length(trim(base_url)) > 0", name="base_url_not_blank"),
        CheckConstraint("length(trim(model)) > 0", name="model_not_blank"),
        CheckConstraint(
            "last_test_status IS NULL OR last_test_status IN ('ok', 'failed')",
            name="last_test_status_allowed",
        ),
        Index("ix_llm_provider_user", "user_id", "created_at"),
        # At most one default per user, enforced by the database rather than
        # by a service-level convention that a race could slip past.
        Index(
            "uq_llm_provider_one_default_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    #: One of :data:`PROVIDER_KEYS`, e.g. ``groq`` or ``custom``.
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    #: The user's own name for this connection, e.g. "Work Groq key".
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    #: The OpenAI-compatible base URL, without a trailing slash.
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    #: The model id to call on that endpoint.
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    #: AES-256-GCM ciphertext of the API key (see app.core.credentials).
    #: Empty only for keyless local endpoints such as Ollama.
    api_key_encrypted: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    #: The result of the most recent connection test, for display in the UI.
    #: A sanitised, user-safe summary only -- never provider response text.
    last_test_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="llm_provider_configs")

    @property
    def has_api_key(self) -> bool:
        """Whether a credential is stored. Never the credential itself."""
        return bool(self.api_key_encrypted)

    def __repr__(self) -> str:  # pragma: no cover - never include the key
        return (
            f"<LlmProviderConfig id={self.id} provider={self.provider_key!r} "
            f"model={self.model!r} is_default={self.is_default}>"
        )
