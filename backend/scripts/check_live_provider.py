"""Smoke-test the AI provider path against a real OpenAI-compatible server.

Run:  python -m scripts.check_live_provider

Defaults to a local Ollama server at ``http://127.0.0.1:11434/v1`` and the
first model it advertises, with no API key (the keyless local-provider case).
For a hosted provider pass ``--base-url``, ``--model`` and ``--api-key`` (or the
matching ``LIVE_PROVIDER_*`` environment variables). The key is never printed.

Three checks are run through the real client and service layers:

1. ``GET /models`` through ``app.ml.groq.list_models``;
2. a prose completion through ``groq_service.run_chat``;
3. a schema-validated completion through ``groq_service.run_structured``.

This is the repeatable live check the test suite cannot be: the suite must not
depend on a provider being installed or reachable, so its success paths use
either a stubbed transport or the opt-in local server used here. It is not a
provider-quality benchmark; it proves the request, authentication and response
handling work against a real HTTP endpoint.
"""

from __future__ import annotations

import argparse
import os
import time
from collections.abc import Sequence

from pydantic import BaseModel

from app.ml import groq
from app.services.groq_service import run_chat, run_structured
from app.services.llm_provider_service import ResolvedProvider

DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
CHAT_PROMPT = "Reply with the single word: ready"
STRUCTURED_PROMPT = "Return a JSON object with answer set to the word ready."


class _Answer(BaseModel):
    answer: str


def _elapsed(start: float) -> str:
    return f"{time.perf_counter() - start:.2f}s"


def _preview(value: str, limit: int = 40) -> str:
    cleaned = " ".join(value.split())
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[:limit]}…"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Exercise the AI provider client against a real OpenAI-compatible "
            "endpoint (default: a local keyless Ollama server)."
        )
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LIVE_PROVIDER_BASE_URL", DEFAULT_BASE_URL),
        help=f"OpenAI-compatible base URL (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("LIVE_PROVIDER_MODEL", ""),
        help="Model id; defaults to the first model the endpoint advertises",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("LIVE_PROVIDER_API_KEY", ""),
        help="Provider API key for a hosted provider (empty for a keyless local server)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Per-call timeout in seconds (default: 120)",
    )
    args = parser.parse_args(argv)
    base_url = args.base_url.strip().rstrip("/")
    api_key = args.api_key.strip()
    requires_api_key = bool(api_key)

    print(f"live provider: {base_url}")

    try:
        models = groq.list_models(
            api_key=api_key,
            base_url=base_url,
            timeout=min(args.timeout, 30),
        )
    except Exception as exc:
        print(f"list_models: FAIL ({type(exc).__name__}: {exc})")
        return 1

    preview = ", ".join(models[:5]) if models else "(none)"
    print(f"models: {len(models)} ({preview})")
    model = args.model.strip() or (models[0] if models else "")
    if not model:
        print("model: FAIL (the endpoint advertised no models; pass --model)")
        return 1
    print(f"model: {model}")

    provider = ResolvedProvider(
        provider_key="live-check",
        label="Live provider check",
        base_url=base_url,
        model=model,
        api_key=api_key,
        requires_api_key=requires_api_key,
        supports_structured_outputs=True,
        timeout_seconds=args.timeout,
        max_retries=0,
        source="user",
    )

    started = time.perf_counter()
    try:
        reply = run_chat(
            [{"role": "user", "content": CHAT_PROMPT}],
            provider=provider,
            temperature=0.0,
            max_completion_tokens=16,
        )
    except Exception as exc:
        print(f"chat: FAIL ({type(exc).__name__}: {exc})")
        return 1
    if not reply.strip():
        print("chat: FAIL (provider returned an empty completion)")
        return 1
    print(f"chat: PASS ({len(reply.strip())} chars, {_elapsed(started)})")

    started = time.perf_counter()
    try:
        answer = run_structured(
            [{"role": "user", "content": STRUCTURED_PROMPT}],
            _Answer,
            provider=provider,
            temperature=0.0,
            max_completion_tokens=64,
            attempts=2,
        )
    except Exception as exc:
        print(f"structured: FAIL ({type(exc).__name__}: {exc})")
        return 1
    if not answer.answer.strip():
        print("structured: FAIL (answer field was empty)")
        return 1
    print(
        f"structured: PASS (answer={_preview(answer.answer)!r}, {_elapsed(started)})"
    )
    print("live provider check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
