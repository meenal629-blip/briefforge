"""Gemini client: structured extraction with model fallbacks, request-format fallbacks, retries and a
per-IP rate limit. Uses only the standard library so there is nothing extra to install.

Why so defensive: model names and the structured-output request format change over time, and this
code must degrade to the rule engine instead of breaking the product."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque

from pydantic import ValidationError

from .schemas import LLMExtraction

# Newest first. Override or prepend with GEMINI_MODEL (comma-separated list is allowed).
DEFAULT_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash"]
BASE = "https://generativelanguage.googleapis.com/v1beta/models"

SCHEMA = {
    "type": "object",
    "properties": {
        "goal": {"type": "string"},
        "requirements": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "quote": {"type": "string"},
            "dimension": {"type": "string", "enum": ["Scope", "Users", "Tech", "Timeline", "Budget"]}},
            "required": ["text", "quote", "dimension"]}},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "ambiguities": {"type": "array", "items": {"type": "object", "properties": {
            "quote": {"type": "string"}, "issue": {"type": "string"}}, "required": ["quote", "issue"]}},
        "deliverables": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "quote": {"type": "string"}}, "required": ["text", "quote"]}},
    },
    "required": ["goal", "requirements", "assumptions", "ambiguities", "deliverables"],
}

PROMPT = """You are a careful requirements analyst. Read the client's raw request and extract structured facts.

STRICT RULES
1. Only list a requirement if the client actually stated it. Each requirement MUST include `quote`: an exact,
   character-for-character copy of a span (max 200 characters) from the request, in the client's own language.
   Never paraphrase inside `quote`. Write `text` in plain English.
2. Do NOT invent features, numbers, dates, budgets or platforms. If it is not in the text, leave it out.
3. A statement the client is unsure about ("maybe", "not sure", "if possible") is NOT a requirement. Put it in
   `ambiguities` instead.
4. `ambiguities`: vague, subjective or undecided wording the client used (quote it exactly) and why it is unclear.
   Flag things like "modern", "soon", "cheap", "like <some app>", "etc", "easy to use".
5. `assumptions`: things a developer might silently assume but the client did NOT say.
6. `deliverables`: concrete things the client expects to receive, each with an exact quote.
7. `goal`: one sentence on the business goal, in the client's meaning.
8. `dimension` is one of Scope, Users, Tech, Timeline, Budget.
Project category: {ptype}.
{shape}
CLIENT REQUEST:
\"\"\"
{text}
\"\"\"
"""
SHAPE_HINT = ('\nReturn ONLY a JSON object shaped like: {"goal": str, "requirements": [{"text": str, "quote": str, '
              '"dimension": str}], "assumptions": [str], "ambiguities": [{"quote": str, "issue": str}], '
              '"deliverables": [{"text": str, "quote": str}]}\n')

STATUS = {"ok": None, "model": None, "variant": None, "error": None, "at": None}
_lock = threading.Lock()


class GeminiError(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


RETIRED = {"gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-3-pro-preview", "gemini-3.1-flash-lite-preview"}


def model_chain() -> list[str]:
    """Configured model(s) first, then the defaults. Models Google has shut down are skipped, so an old
    GEMINI_MODEL value left in the host's settings cannot break anything."""
    chain: list[str] = []
    for m in (os.environ.get("GEMINI_MODEL", "") or "").split(","):
        m = m.strip()
        if m and m not in chain and m not in RETIRED:
            chain.append(m)
    for m in DEFAULT_MODELS:
        if m not in chain:
            chain.append(m)
    return chain


def _upper_types(node):
    """Legacy `responseSchema` wants OpenAPI-style upper-case type names."""
    if isinstance(node, dict):
        return {k: (v.upper() if k == "type" and isinstance(v, str) else _upper_types(v)) for k, v in node.items()}
    if isinstance(node, list):
        return [_upper_types(x) for x in node]
    return node


def _body(variant: str, prompt: str) -> dict:
    cfg: dict = {"temperature": 0.1}
    if variant == "new":
        cfg["responseFormat"] = {"text": {"mimeType": "application/json", "schema": SCHEMA}}
    elif variant == "legacy":
        cfg["responseMimeType"] = "application/json"
        cfg["responseSchema"] = _upper_types(SCHEMA)
    else:  # "plain": no schema, the prompt carries the shape
        cfg["responseMimeType"] = "application/json"
    return {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg}


def _post(model: str, body: dict, key: str, timeout: int) -> dict:
    req = urllib.request.Request(f"{BASE}/{model}:generateContent", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _parse(data: dict) -> LLMExtraction:
    try:
        parts = data["candidates"][0]["content"]["parts"]
        raw = "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError, TypeError) as e:
        reason = (data.get("promptFeedback") or {}).get("blockReason") or "no candidates"
        raise GeminiError(f"Gemini returned no answer ({reason})") from e
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    try:
        return LLMExtraction.model_validate(json.loads(raw))
    except (ValidationError, json.JSONDecodeError) as e:
        raise GeminiError("Gemini returned a malformed structure") from e


def extract(text: str, project_type: str, timeout: int = 40) -> tuple[LLMExtraction, dict]:
    """Return (extraction, meta). Tries each model; per model tries new -> legacy -> plain request formats."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise GeminiError("GEMINI_API_KEY is not set")
    last = "no model could be reached"
    for model in model_chain():
        for variant in ("new", "legacy", "plain"):
            prompt = PROMPT.format(ptype=project_type, text=text, shape=SHAPE_HINT if variant == "plain" else "")
            fail = None  # why this request format failed
            for attempt in (1, 2):
                try:
                    data = _post(model, _body(variant, prompt), key, timeout)
                    ex = _parse(data)
                    meta = {"model": model, "variant": variant}
                    with _lock:
                        STATUS.update(ok=True, error=None, at=time.time(), **meta)
                    return ex, meta
                except urllib.error.HTTPError as e:
                    fail, last = e.code, f"{model}: HTTP {e.code}"
                    if e.code in (401, 403):
                        raise GeminiError("Gemini rejected the API key (check GEMINI_API_KEY)") from e
                    if e.code in (429, 500, 502, 503, 504) and attempt == 1:
                        time.sleep(2.0)
                        continue
                    break
                except GeminiError as e:
                    fail, last = "parse", f"{model}/{variant}: {e}"
                    break
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    fail, last = "net", f"{model}: network error ({getattr(e, 'reason', e)})"
                    break
            # A 400 or an unparseable answer means "this request format is not liked": try the next format.
            # Anything else (unknown model, quota, outage, network) will not improve with another format.
            if fail not in (400, "parse"):
                break
    with _lock:
        STATUS.update(ok=False, error=last, at=time.time())
    raise GeminiError(f"Gemini unavailable ({last})")


# ------------------------------------------------------------ rate limiting

_hits: dict[str, deque] = defaultdict(deque)


def allow(ip: str) -> bool:
    """At most GEMINI_HOURLY_LIMIT AI analyses per client IP per hour, so a public link cannot drain the key."""
    limit = int(os.environ.get("GEMINI_HOURLY_LIMIT", "40") or 40)
    now = time.time()
    q = _hits[ip or "?"]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True
