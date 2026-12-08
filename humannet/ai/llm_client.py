"""Shared lightweight LLM REST client for optional Gemini and OpenAI enrichment."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from humannet.config import Settings, get_settings


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any] | None:
    """Execute a JSON POST request and return parsed JSON or None on network/parse error."""
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        return None


def _call_gemini(
    settings: Settings,
    prompt: str,
    system_prompt: str | None,
    json_mode: bool,
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> tuple[str, str] | None:
    """Invoke Google Gemini REST API and extract text response."""
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    combined = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
    gen_cfg: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
    body = _post_json(url, {"contents": [{"parts": [{"text": combined}]}], "generationConfig": gen_cfg}, {}, timeout)
    if not isinstance(body, dict):
        return None
    try:
        text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
        return text, f"Gemini ({settings.gemini_model}) + Hybrid-AI"
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


def _call_openai(
    settings: Settings,
    prompt: str,
    system_prompt: str | None,
    json_mode: bool,
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> tuple[str, str] | None:
    """Invoke OpenAI Chat Completions REST API and extract text response."""
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    body = _post_json(
        "https://api.openai.com/v1/chat/completions",
        payload,
        {"Authorization": f"Bearer {settings.openai_api_key}"},
        timeout,
    )
    if not isinstance(body, dict):
        return None
    try:
        text = body["choices"][0]["message"]["content"].strip()
        return text, f"OpenAI ({settings.openai_model}) + Hybrid-AI"
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


def call_optional_llm(
    prompt: str,
    *,
    system_prompt: str | None = None,
    json_mode: bool = False,
    temperature: float = 0.1,
    max_tokens: int = 250,
    timeout: float = 4.0,
) -> tuple[str, str] | None:
    """Call configured Gemini or OpenAI endpoint; return `(text, provider)` or `None`."""
    settings = get_settings()
    if settings.gemini_api_key:
        return _call_gemini(settings, prompt, system_prompt, json_mode, temperature, max_tokens, timeout)
    if settings.openai_api_key:
        return _call_openai(settings, prompt, system_prompt, json_mode, temperature, max_tokens, timeout)
    return None
