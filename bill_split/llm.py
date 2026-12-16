"""Two OpenAI-compatible model routes, with retries that wait longer each time.

- vision: a Gemini vision model through fal.ai's OpenRouter route (key: FAL_KEY_B64, the key in base64)
- text:   ASI:One `asi1` (key: ASI_ONE_API_KEY)

Keys are read from the environment only and never printed.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time

import httpx

VISION_URL = "https://fal.run/openrouter/router/openai/v1/chat/completions"
VISION_MODEL = os.environ.get("BILL_SPLIT_VISION_MODEL", "google/gemini-4-hydrogen")
TEXT_URL = "https://api.asi1.ai/v1/chat/completions"
TEXT_MODEL = os.environ.get("BILL_SPLIT_TEXT_MODEL", "asi1")
WAITS = (2, 5, 15, 30, 60, 60)
FALLBACK = os.environ.get("BILL_SPLIT_TEXT_FALLBACK", "vision")   # "vision": Gemini answers when asi1 is rate-limited
served: dict[str, int] = {}                                     # which model answered, for the test reports
last = threading.local()                                        # last.model: the model that answered this thread's last call


class ModelError(RuntimeError):
    pass


def _headers(route: str) -> dict:
    if route == "vision":
        b64 = os.environ.get("FAL_KEY_B64")
        if not b64:
            raise ModelError("FAL_KEY_B64 is not set")
        return {"Authorization": f"Key {base64.b64decode(b64).decode().strip()}"}
    key = os.environ.get("ASI_ONE_API_KEY")
    if not key:
        raise ModelError("ASI_ONE_API_KEY is not set")
    return {"Authorization": f"Bearer {key}"}


def call(route: str, messages: list, timeout: float = 120) -> str:
    """The reply text from the route's model. If asi1 is still rate-limited after one retry (its request
    quota is shared), the same messages go to the vision route's model instead (counted in `served`)."""
    try:
        text = _call(route, messages, timeout)
        served[route] = served.get(route, 0) + 1
        last.model = VISION_MODEL if route == "vision" else TEXT_MODEL
        return text
    except QuotaError:
        if route != "text" or FALLBACK != "vision":
            raise
        served["text_fallback"] = served.get("text_fallback", 0) + 1
        text = _call("vision", messages, timeout)
        last.model = VISION_MODEL
        return text


class ReplyError(ValueError):
    """The model answered, but not with the JSON asked for."""


class QuotaError(ModelError):
    pass


def _call(route: str, messages: list, timeout: float = 120) -> str:
    """The reply text. Retries network errors, 429 and 5xx (also when a gateway wraps them in a 400).
    The vision route starts on the cheaper flex tier and moves to the standard tier after two busy replies."""
    url, model = (VISION_URL, VISION_MODEL) if route == "vision" else (TEXT_URL, TEXT_MODEL)
    body = {"model": model, "messages": messages, "temperature": 0}
    if route == "vision":
        body["service_tier"] = "flex"
    busy = 0
    last = ""
    for attempt, wait in enumerate((0,) + WAITS):
        if wait:
            time.sleep(wait)
        try:
            r = httpx.post(url, headers=_headers(route), json=body, timeout=timeout)
        except httpx.HTTPError as e:
            last = f"{type(e).__name__}"
            busy += 1
        else:
            text = r.text[:400]
            if r.status_code == 200:
                try:
                    choice = r.json()["choices"][0]
                    if choice.get("finish_reason") == "error":
                        raise KeyError("finish_reason error")
                    return choice["message"]["content"] or ""
                except (KeyError, IndexError, ValueError, TypeError):
                    last = "bad reply"
                    busy += 1
            elif r.status_code == 429 and route == "text" and (attempt >= 1 or '"window":"eon"' in r.text.replace(" ", "")):
                raise QuotaError("asi1 is rate-limited")
            elif r.status_code in (408, 429) or r.status_code >= 500 or (
                    r.status_code == 400 and any(c in text for c in ('"code": 5', '"code":5', "504", "503", "429", "timeout"))):
                last = f"HTTP {r.status_code}"
                busy += 1
            else:
                raise ModelError(f"{route} model refused the call: HTTP {r.status_code}")
        if route == "vision" and busy >= 2 and body.get("service_tier") == "flex":
            body.pop("service_tier")          # flex is busy; pay the standard price instead of stalling
    raise ModelError(f"{route} model failed after {len(WAITS) + 1} tries ({last})")


def parse_json(raw: str) -> dict:
    s = raw.strip()
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end < start:
        raise ReplyError("no JSON object in the reply")
    try:
        data = json.loads(s[start:end + 1])
    except json.JSONDecodeError as e:
        raise ReplyError(f"reply is not valid JSON ({e.msg})") from e
    if not isinstance(data, dict):
        raise ReplyError("reply is not an object")
    return data


def image_part(data: bytes, mime: str = "image/jpeg") -> dict:
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}}
