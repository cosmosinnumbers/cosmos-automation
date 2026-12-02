"""Plain .srt writing without the video pipeline (no numpy/PIL): used by the captions backfill."""
from __future__ import annotations

import re

MAX_LINE = 42


def ts(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def blocks(sentence: str) -> list[str]:
    """A sentence in blocks of at most two lines of MAX_LINE characters (as video/ytf/captions.py)."""
    out, cur = [], []
    for w in sentence.split():
        if len(" ".join(cur + [w])) > MAX_LINE * 2 - 4 and cur:
            out.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        out.append(cur)
    res = []
    for b in out:
        text = " ".join(b)
        if len(text) > MAX_LINE and len(b) > 1:
            k = min(range(1, len(b)), key=lambda i: abs(len(" ".join(b[:i])) - len(" ".join(b[i:]))))
            text = " ".join(b[:k]) + "\n" + " ".join(b[k:])
        res.append(text)
    return res


def even_srt(text: str, duration: float, gap: float = 0.15) -> str:
    """The narration spread over `duration` seconds by character count, a short pause after every sentence."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if s.strip()]
    if not sents or duration <= 0:
        return ""
    chars = sum(len(s) for s in sents)
    speak = max(0.5, duration - gap * (len(sents) - 1))
    t, n, out = 0.0, 0, []
    for s in sents:
        d = speak * len(s) / chars
        bl = blocks(s)
        tot = sum(len(b) for b in bl) or 1
        a = t
        for b in bl:
            e = a + d * len(b) / tot
            n += 1
            out.append(f"{n}\n{ts(a)} --> {ts(e)}\n{b}")
            a = e
        t += d + gap
    return "\n\n".join(out) + "\n"
