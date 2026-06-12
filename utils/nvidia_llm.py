from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

NVIDIA_API_BASE = os.getenv("NVIDIA_API_BASE", "https://integrate.api.nvidia.com/v1").rstrip("/")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "minimaxai/minimax-m2.7")
NVIDIA_FALLBACK_MODEL = os.getenv(
    "NVIDIA_FALLBACK_MODEL",
    "nvidia/llama-3.3-nemotron-super-49b-v1.5",
).strip()


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    if not NVIDIA_API_KEY:
        raise RuntimeError("NVIDIA_API_KEY is not set")
    return OpenAI(base_url=NVIDIA_API_BASE, api_key=NVIDIA_API_KEY)


def _extract_text(message: object) -> str:
    content = getattr(message, "content", None)
    if isinstance(content, str) and content.strip():
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            text = ""
            if isinstance(item, dict):
                text = str(item.get("text") or item.get("content") or "").strip()
            else:
                text = str(getattr(item, "text", "") or getattr(item, "content", "") or "").strip()
            if text:
                parts.append(text)
        if parts:
            return "".join(parts).strip()

    for field in ("reasoning_content", "refusal", "output_text", "text"):
        value = getattr(message, field, None)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _message_debug(message: object) -> str:
    fields = {}
    for field in ("content", "refusal", "reasoning_content", "tool_calls", "role"):
        value = getattr(message, field, None)
        if value not in (None, "", [], {}):
            fields[field] = value
    return repr(fields) if fields else repr(message)


def _chat_once(
    *,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    top_p: float,
    max_tokens: int,
) -> str:
    response = _client().chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens,
        stream=False,
    )

    try:
        choice = response.choices[0]
        message = choice.message
    except (AttributeError, IndexError, TypeError) as exc:
        raise RuntimeError("NVIDIA API returned an unexpected response") from exc

    text = _extract_text(message)
    if text:
        return text

    finish_reason = getattr(choice, "finish_reason", None)
    debug = _message_debug(message)
    raise RuntimeError(
        "NVIDIA API returned an empty response"
        + (f" (finish_reason={finish_reason})" if finish_reason else "")
        + f"; message={debug}"
    )


def chat_completion(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.1,
    top_p: float = 0.95,
    max_tokens: int = 900,
) -> str:
    try:
        primary_model = model or NVIDIA_MODEL
        try:
            return _chat_once(
                model=primary_model,
                messages=messages,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
            )
        except RuntimeError as exc:
            if "empty response" not in str(exc).lower() or not NVIDIA_FALLBACK_MODEL or NVIDIA_FALLBACK_MODEL == primary_model:
                raise

            fallback_text = _chat_once(
                model=NVIDIA_FALLBACK_MODEL,
                messages=messages,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
            )
            return fallback_text
    except Exception as exc:
        raise RuntimeError(f"NVIDIA API request failed: {exc}") from exc
