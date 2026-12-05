"""Translated captions for the long videos (owner 26/10/2026: .srt in several languages, Italian included, on every
YouTube video, future ones too).

  python tools/srt_translate.py longform/<id>/out/<id>.srt [--langs it,es,pt,de,hi,ar]

Hindi and Arabic since 02/12/2026 (owner: "aggiungi i sottotitoli per YouTube per la lingua indiana e araba"); the
Shorts get their tracks too (shorts-build), older videos through tools/captions_backfill.py.

Writes <id>.<lang>.srt next to the English file, same cue numbers and timings, only the text translated. The free
writers of the pipeline do the work (Gemini, then Claude/GLM/Groq as in auto_short.gemini). A language that fails
is skipped with a warning: captions never stop a video. Numbers must survive the translation (the English cue's
digits must all be in the translated cue, separators aside), or that language is dropped.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video" / "ytf"))

NAMES = {"it": "Italian", "es": "Spanish", "pt": "Portuguese (Brazil)", "de": "German", "fr": "French",
         "hi": "Hindi (Devanagari script)", "ar": "Modern Standard Arabic"}
DEFAULT = "it,es,pt,de,hi,ar"
BATCH = 30   # cues per call: ~300 words, small enough for the free writers' token limits (60 lost lines)

PROMPT = """Translate these YouTube captions of an English space documentary into {lang}.
Rules: one translation per input line, same order, same count ({n} lines). Keep every number exactly as written in
Western digits 0-9 (you may adapt only the thousands/decimal separators). Keep proper names (NASA, LOOK UP, Geminids -> the usual
{lang} name is fine). Short, natural spoken {lang}. No notes.
Return JSON only: {{"lines": ["...", "..."]}}

Lines:
{lines}"""


def parse(srt: str) -> list[tuple[str, str, str]]:
    out = []
    for block in re.split(r"\n\s*\n", srt.strip()):
        rows = block.strip().splitlines()
        if len(rows) >= 3 and "-->" in rows[1]:
            out.append((rows[0].strip(), rows[1].strip(), " ".join(r.strip() for r in rows[2:])))
    return out


def digits(s: str) -> list[str]:
    """Every number of a line, separators dropped. Hindi and Arabic may write ٤٥ or ४५ or use ٫ ٬ as separators:
    every Unicode digit counts as its value."""
    s = "".join(str(int(c)) if c.isdigit() and not c.isascii() else c for c in s).replace("٫", ".").replace("٬", ",")
    return [re.sub(r"[.,\s]", "", n) for n in re.findall(r"[0-9][0-9.,]*", s)]


def translate(texts: list[str], lang: str) -> list[str] | None:
    import auto_short as a
    out = []
    for i in range(0, len(texts), BATCH):
        part = texts[i:i + BATCH]
        msg = [{"role": "user", "parts": [{"text": PROMPT.format(lang=NAMES.get(lang, lang), n=len(part),
                                                                  lines=json.dumps(part, ensure_ascii=False))}]}]
        try:
            j = None
            # 03/12/2026: Gemini's free quota was used up (429 on every model) and its 10 slow retries per batch
            # ran the backfill into its 60-minute limit: TRANSLATE_FIRST=backup asks the backup writers first
            if os.environ.get("TRANSLATE_FIRST") == "backup":
                out = a.backup_llm(msg)
                j = out[1] if out else None
            if j is None:
                _, j = a.gemini(msg, search=False)
        except SystemExit as e:   # every writer down: this language is skipped
            print(f"  {lang}: no writer ({str(e)[:120]})")
            return None
        lines = (j or {}).get("lines") or []
        if len(lines) != len(part):
            print(f"  {lang}: batch {i // BATCH + 1} came back with {len(lines)}/{len(part)} lines")
            return None
        # 02/12/2026: "9 p.m." -> "21" threw away the whole Italian track. A changed number keeps the English
        # line for that cue; more than 5% of such cues means a bad translation and the language is dropped
        bad = 0
        for k, (en, tr) in enumerate(zip(part, lines)):
            if sorted(digits(en)) != sorted(digits(str(tr))):
                print(f"  {lang}: numbers changed in '{en[:60]}' -> '{str(tr)[:60]}': English kept")
                lines[k], bad = en, bad + 1
        if bad > max(2, len(part) // 20):
            return None
        out += [str(x).strip() for x in lines]
        time.sleep(8)   # Groq free tier: tokens per minute
    return out


def translate_srt(srt: str, lang: str, attempts: int = 2) -> str | None:
    """The .srt in another language (same cues and timings), or None if no writer could do it."""
    cues = parse(srt)
    if not cues:
        return None
    for attempt in range(1, attempts + 1):
        tr = translate([c[2] for c in cues], lang)
        if tr:
            return "\n\n".join(f"{n}\n{t}\n{x}" for (n, t, _), x in zip(cues, tr)) + "\n"
        print(f"  {lang}: attempt {attempt} failed")
    return None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    src = Path(sys.argv[1])
    langs = sys.argv[sys.argv.index("--langs") + 1] if "--langs" in sys.argv else DEFAULT
    cues = parse(src.read_text("utf-8"))
    if not cues:
        sys.exit(f"{src}: no cues")
    stem = src.name[:-4]
    for lang in [x.strip() for x in langs.split(",") if x.strip()]:
        tr = None
        for attempt in (1, 2):
            tr = translate([c[2] for c in cues], lang)
            if tr:
                break
            print(f"  {lang}: attempt {attempt} failed")
        if not tr:
            print(f"WARNING {lang}: captions not translated")
            continue
        body = "\n\n".join(f"{n}\n{t}\n{x}" for (n, t, _), x in zip(cues, tr)) + "\n"
        (src.parent / f"{stem}.{lang}.srt").write_text(body, "utf-8")
        print(f"{lang}: {len(tr)} cues -> {stem}.{lang}.srt")


if __name__ == "__main__":
    main()
