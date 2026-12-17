"""Encryption at rest for user-supplied provider API keys.

Users can bring their own LLM provider key in LLM Settings. That key is a
credential, so it is never stored in plain text: it is sealed with
AES-256-GCM before it reaches the database, and it is opened only in memory,
only at the moment a provider call is made, and never logged, never returned
by an API response, and never written into an audit row.

Key derivation is HKDF-SHA256 over ``LLM_ENCRYPTION_KEY`` when that is set, or
over ``JWT_SECRET_KEY`` otherwise. Deriving rather than using the configured
string directly means a passphrase-shaped value of any length yields a proper
32-byte AES key, and the two uses (signing tokens, sealing credentials) never
share key material even when they share a source secret.

Rotating either source secret makes previously sealed keys unreadable. That
is deliberate: decryption fails closed with
:class:`CredentialDecryptionError`, the affected configuration reports itself
unusable, and the user re-enters the key. A silent fallback to some other
credential would bill the wrong account.
"""

from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import Settings, get_settings

#: Version prefix on every sealed value, so a future format can be told apart
#: from this one at read time instead of failing opaquely.
_FORMAT_PREFIX = "v1."

#: Associated data binds a ciphertext to this application and purpose, so a
#: sealed value copied into another column or another system will not open.
_ASSOCIATED_DATA = b"careerlens-llm-provider-api-key-v1"

_NONCE_BYTES = 12


class CredentialDecryptionError(ValueError):
    """A stored provider key could not be opened.

    The message is deliberately generic: it carries neither the ciphertext nor
    any part of the plaintext, so it is safe to surface in a log line and in
    an API error.
    """


def _derive_key(settings: Settings) -> bytes:
    """The 32-byte AES key for this deployment, derived from configuration."""
    material = settings.llm_encryption_key.strip() or settings.jwt_secret_key
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"careerlens-llm-provider-encryption-v1",
        info=b"llm-provider-api-key-encryption-v1",
    )
    return hkdf.derive(material.encode("utf-8"))


def encrypt_api_key(plaintext: str, settings: Settings | None = None) -> str:
    """Seal one provider API key for storage. Returns an opaque string."""
    if not plaintext:
        return ""
    resolved = settings or get_settings()
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = AESGCM(_derive_key(resolved)).encrypt(
        nonce, plaintext.encode("utf-8"), _ASSOCIATED_DATA
    )
    sealed = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
    return f"{_FORMAT_PREFIX}{sealed}"


def decrypt_api_key(sealed: str, settings: Settings | None = None) -> str:
    """Open a value produced by :func:`encrypt_api_key`.

    Raises:
        CredentialDecryptionError: the value is malformed, was sealed under a
            different key, or has been tampered with.
    """
    if not sealed:
        return ""
    if not sealed.startswith(_FORMAT_PREFIX):
        raise CredentialDecryptionError(
            "The saved provider credential could not be read. Please re-enter "
            "the API key in LLM settings."
        )
    try:
        raw = base64.urlsafe_b64decode(sealed[len(_FORMAT_PREFIX):].encode("ascii"))
        nonce, ciphertext = raw[:_NONCE_BYTES], raw[_NONCE_BYTES:]
        plaintext = AESGCM(_derive_key(settings or get_settings())).decrypt(
            nonce, ciphertext, _ASSOCIATED_DATA
        )
    except (InvalidTag, ValueError) as exc:
        raise CredentialDecryptionError(
            "The saved provider credential could not be read. Please re-enter "
            "the API key in LLM settings."
        ) from exc
    return plaintext.decode("utf-8")
