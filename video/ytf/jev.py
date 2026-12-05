"""Jev (TypeSafe System One) inside the GitHub Actions pipelines: calibrated judgments, not text generation.

Owner request (05/12/2026): use Jev on GitHub too, to choose news and check content before it goes out.
Where it is used:
  - auto_short.rss_items: every candidate news item of the agency feeds gets a "would a space-curious viewer stop
    scrolling for this" score and an "is this real space science/exploration news" probability. The feed list is
    reordered by them (news radar heat still counts). Same list for the Short (07:15/15:00) and the Threads news.
  - threads_build.news: the final pick among the QC-approved Threads posts blends the rule score with Jev's
    engagement score of the written post.
  - auto_short.check: the narration is checked against the source excerpts; a narration Jev judges clearly not
    supported (p < JEV_FACT_MIN, default 0.1) goes back to the writer, like any other failed check.

Secret: TYPESAFE_API_KEY (repo secret; https://console.typesafe.ai/keys). Off switch: repo variable JEV_ENABLED=false.
Fails open: no key, a timeout, an HTTP error or a strange answer all return None and the caller keeps its old logic.
Every call is logged without any text in logs/jev-log.jsonl (tokens, latency, ok).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-latest"
MAX_CALLS = 12          # per run: a safety cap on spend, far above the 2-3 calls a normal run makes
ITEM_CHARS = 1500       # per candidate text in a request (Jev's context is ~32K tokens)
LOG = Path(__file__).resolve().parents[2] / "logs" / "jev-log.jsonl"
_calls = 0
_dead = False           # 401/403: wrong key, no more calls in this run


def available() -> bool:
    return bool(os.environ.get("TYPESAFE_API_KEY")) and os.environ.get("JEV_ENABLED") != "false" and not _dead


def _log(entry: dict) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}) + "\n")
    except OSError:
        pass


def ask(state, questions: dict, purpose: str = "") -> dict | None:
    """One System One request. Returns the `answers` dict, or None on any problem (fail open)."""
    global _calls, _dead
    if not available() or _calls >= MAX_CALLS or not questions:
        return None
    _calls += 1
    body = {"model": os.environ.get("JEV_MODEL") or MODEL, "state": state, "questions": questions}
    t0 = time.time()
    for attempt in range(3):
        try:
            r = requests.post(URL, json=body, timeout=60, headers={
                "Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}", "Content-Type": "application/json"})
        except requests.RequestException as e:
            print(f"  Jev {purpose}: {type(e).__name__}", flush=True)
            time.sleep(3 + 5 * attempt)
            continue
        if r.status_code in (401, 403):
            _dead = True
            print(f"  Jev {purpose}: HTTP {r.status_code} (key refused): Jev off for this run", flush=True)
            _log({"purpose": purpose, "ok": False, "status": r.status_code})
            return None
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(5 + 10 * attempt)
            continue
        if r.status_code != 200:
            print(f"  Jev {purpose}: HTTP {r.status_code} {r.text[:150]}", flush=True)
            break
        try:
            data = r.json()
            answers = data["answers"]
            assert isinstance(answers, dict)
        except (ValueError, KeyError, AssertionError):
            print(f"  Jev {purpose}: answer without answers", flush=True)
            break
        u = data.get("usage") or {}
        _log({"purpose": purpose, "ok": True, "model": data.get("model"), "questions": len(questions),
              "in": u.get("input_tokens"), "out": u.get("output_tokens"), "sec": round(time.time() - t0, 1)})
        return answers
    _log({"purpose": purpose, "ok": False})
    return None


def _clip(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= ITEM_CHARS else text[:ITEM_CHARS] + " [...]"


def score_items(texts: list[str], instructions: str, levels: list[str], context: str = "",
                purpose: str = "score") -> list[float] | None:
    """Each text scored on the ordered levels (lowest first), independently. Returns values in 0..1 (score divided
    by the top level), one per text, or None. A text Jev did not answer gets 0.5 (neutral)."""
    if not texts:
        return None
    state = {"items": {f"i{k}": _clip(t) for k, t in enumerate(texts)}}
    if context:
        state["context"] = context
    qs = {f"i{k}": {"type": "score", "instructions": f"{instructions} Judge only `items.i{k}`, on its own.",
                    "criteria": levels} for k in range(len(texts))}
    ans = ask(state, qs, purpose)
    if ans is None:
        return None
    top = max(1, len(levels) - 1)
    out = []
    for k in range(len(texts)):
        a = ans.get(f"i{k}") or {}
        v = a.get("score")
        out.append(min(1.0, max(0.0, float(v) / top)) if isinstance(v, (int, float)) else 0.5)
    return out


def check_items(texts: list[str], instructions: str, true: str = "", false: str = "", context: str = "",
                purpose: str = "check") -> list[float] | None:
    """Probability of yes for each text, independently, or None. Missing answers get 0.5."""
    if not texts:
        return None
    state = {"items": {f"i{k}": _clip(t) for k, t in enumerate(texts)}}
    if context:
        state["context"] = context
    crit = {"true": true, "false": false} if true or false else None
    qs = {}
    for k in range(len(texts)):
        q = {"type": "noul", "instructions": f"{instructions} Judge only `items.i{k}`, on its own."}
        if crit:
            q["criteria"] = crit
        qs[f"i{k}"] = q
    ans = ask(state, qs, purpose)
    if ans is None:
        return None
    return [float((ans.get(f"i{k}") or {}).get("noul", 0.5)) for k in range(len(texts))]


def supported(claim_text: str, sources: str, purpose: str = "facts") -> float | None:
    """Probability that every factual claim of `claim_text` is supported by `sources`, or None."""
    state = {"script": claim_text[:4000], "sources": sources[:60000]}
    ans = ask(state, {"ok": {
        "type": "noul",
        "instructions": "Is every factual claim and every number in `script` supported by `sources`? Rounding "
                        "('about', 'nearly') and vivid comparisons computed from source numbers are fine; a number, "
                        "name, date or event that is absent from or contradicted by `sources` is not.",
        "criteria": {"true": "All claims are backed by the sources",
                     "false": "At least one claim is missing from or contradicted by the sources"}}}, purpose)
    if ans is None:
        return None
    v = (ans.get("ok") or {}).get("noul")
    return float(v) if isinstance(v, (int, float)) else None


# ---- the judgments used by the pipelines -------------------------------------------------------------------------

VIRAL_LEVELS = [
    "Routine agency or institutional update: nobody outside the field would stop scrolling",
    "Mildly interesting to space fans, nothing to share",
    "A clear discovery or event with a concrete number that space fans would watch",
    "A surprising finding with a striking, picturable number that a general audience would share",
    "Jaw-dropping: record, first-ever, or a mind-bending scale that people would rewatch and send to friends",
]


def rank_news(items: list[dict]) -> list[dict]:
    """Adds it['jev'] (0..1, viral potential) and it['jev_space'] (probability of real space science/exploration news)
    to the feed items; returns them unchanged when Jev is off. Only titles + summaries are sent (no page fetches)."""
    if not available() or not items:
        return items
    texts = [f"{it.get('title', '')}. {it.get('summary', '')[:600]}" for it in items[:40]]
    ctx = ("Candidate news for 'Cosmos in Numbers', a faceless English YouTube Shorts / Threads channel about space told "
           "through real numbers. Audience: curious general public, not specialists.")
    viral = score_items(texts, "How likely is this news item to make a space-curious viewer stop scrolling and watch a "
                        "60-second Short about it?", VIRAL_LEVELS, ctx, "news-viral")
    space = check_items(texts, "Is this item a piece of space science or space exploration news (a discovery, "
                        "observation, mission event or sky event), not agency business, education, aeronautics, "
                        "awards or policy?", context=ctx, purpose="news-space")
    if viral is None and space is None:
        return items
    for k, it in enumerate(items[:40]):
        if viral is not None:
            it["jev"] = round(viral[k], 3)
        if space is not None:
            it["jev_space"] = round(space[k], 3)
    return items


ENGAGE_LEVELS = [
    "Flat: reads like a press release, no reason to react",
    "Informative but forgettable",
    "Good: a clear hook and a number people can picture",
    "Strong: a hook that stops the scroll and invites replies or shares",
]


def engage_scores(texts: list[str]) -> list[float] | None:
    """0..1 engagement potential of finished social posts (Threads), or None."""
    return score_items(texts, "How well does this finished Threads post hook a space-curious reader and invite them to "
                       "reply, like or share?", ENGAGE_LEVELS,
                       "Posts of 'Cosmos in Numbers', a space channel built on real numbers.", "threads-engage")
