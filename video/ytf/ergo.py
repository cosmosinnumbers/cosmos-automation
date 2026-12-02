"""Amazon Ergo (open-weight model, launched at re:Invent on 01/12/2026) as writer, reviewer and director, through
Amazon Bedrock's OpenAI-compatible endpoint.

Why (sales review 02/12/2026): the weekly long video, the only YouTube video with clickable product links, has failed
since 21/11 because the free writers ran out of quota (Gemini 429, GLM no credit, Groq TPM). Ergo costs about $1 per
million input tokens and $3 per million output tokens on Bedrock: a few cents per video.

Secrets (repo, never in chat): ERGO_API_KEY = a Bedrock API key (AWS console > Bedrock > API keys; the standard AWS
name AWS_BEARER_TOKEN_BEDROCK works too). Optional: ERGO_REGION (default us-west-2), ERGO_MODELS (comma list, default
global.amazon.ergo-1.0,us.amazon.ergo-1.0: the bare id amazon.ergo-1.0 answers 400, an inference profile is needed).
Switch it off with ERGO_ENABLED=false.
chat() has the same contract as glm.chat(): (raw text, parsed JSON) or None, never raises; every JSON answer goes
through the caller's `check`, like any other writer's.
"""
from __future__ import annotations

import json
import os
import time

import requests

FALLBACK_MODELS = "global.amazon.ergo-1.0,us.amazon.ergo-1.0"
_DEAD = False  # set on 401/403: wrong key or model access not granted, no more calls in this run


def _key() -> str:
    return os.environ.get("ERGO_API_KEY") or os.environ.get("AWS_BEARER_TOKEN_BEDROCK") or ""


def available() -> bool:
    return bool(_key()) and os.environ.get("ERGO_ENABLED") != "false" and not _DEAD


def base() -> str:
    region = os.environ.get("ERGO_REGION") or "us-west-2"
    return f"https://bedrock-runtime.{region}.amazonaws.com/openai/v1"


def models() -> list[str]:
    return [m.strip() for m in (os.environ.get("ERGO_MODELS") or FALLBACK_MODELS).split(",") if m.strip()]


def chat(messages: list[dict], *, check=None, temperature: float = 0.4, max_tokens: int = 8000,
         thinking: bool = False, timeout: int = 300):
    """messages: the Gemini-style list used everywhere in this repo ([{role: user|model, parts: [{text}]}]).
    `thinking` is accepted for the same signature as glm.chat and ignored (Ergo has no switch for it)."""
    global _DEAD
    if not available():
        return None
    key = _key()
    chat_msgs = [{"role": "assistant" if m["role"] == "model" else "user",
                  "content": "".join(p.get("text", "") for p in m["parts"])} for m in messages]
    for model in models()[:3]:
        body = {"model": model, "messages": chat_msgs, "temperature": temperature, "max_tokens": max_tokens,
                "response_format": {"type": "json_object"}}
        for attempt in range(3):
            try:
                r = requests.post(f"{base()}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                  json=body, timeout=timeout)
            except requests.RequestException as e:
                print(f"  Ergo {model}: {type(e).__name__}", flush=True)
                break
            if r.status_code == 400 and "response_format" in body:   # JSON mode not supported: cut the JSON out
                body.pop("response_format")
                continue
            if r.status_code in (401, 403):
                _DEAD = True
                print(f"  Ergo HTTP {r.status_code}: key refused or model access not granted, skipped for this run",
                      flush=True)
                return None
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                print(f"  Ergo {model} HTTP {r.status_code}: retrying", flush=True)
                time.sleep(10)
                continue
            if r.status_code != 200:
                print(f"  Ergo {model} HTTP {r.status_code}: {r.text[:200]}", flush=True)
                break
            try:
                text = r.json()["choices"][0]["message"]["content"] or ""
                data = json.loads(text[text.index("{"): text.rindex("}") + 1])
            except (ValueError, KeyError, IndexError, TypeError) as e:
                print(f"  Ergo {model}: unusable answer ({type(e).__name__})", flush=True)
                break
            problems = check(data) if check else []
            if problems:
                print(f"  Ergo {model}: answer rejected ({'; '.join(problems)[:200]})", flush=True)
                break
            print(f"  written by Ergo {model}", flush=True)
            return text, data
    return None
