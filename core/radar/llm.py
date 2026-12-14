"""Thin async wrapper over the Gemini (google-genai) SDK, JSON mode only.

Used by eligibility labelling and Luma field extraction. The SDK is synchronous,
so calls run in a worker thread. Returns parsed JSON or None; callers must
degrade gracefully when None (or when the key is unset).
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from . import config

_client = None


def available() -> bool:
    return config.gemini_key_set()


def _get_client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=config.gemini_api_key())
    return _client


async def generate_json(prompt: str, *, model: Optional[str] = None) -> Optional[Any]:
    if not available():
        return None
    model = model or config.GEMINI_MODEL

    def _call() -> Optional[str]:
        from google.genai import types
        resp = _get_client().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        return resp.text

    try:
        text = await asyncio.to_thread(_call)
    except Exception:
        return None
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        # Occasionally a model wraps JSON in prose/fences; salvage the body.
        import re
        m = re.search(r"(\[.*\]|\{.*\})", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                return None
        return None
