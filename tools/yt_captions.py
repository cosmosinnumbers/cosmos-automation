"""Caption tracks on our YouTube videos, shared by the uploaders and tools/captions_backfill.py.

Owner 26/10/2026: captions in several languages, Italian included, on every video, future ones too.
Owner 02/12/2026: "aggiungi i sottotitoli per YouTube per la lingua indiana e araba" -> Hindi and Arabic as well,
on the Shorts too.

Every track is logged in logs/captions-log.jsonl ({vid, lang, ref, at}): the backfill knows what is already on a
video without paying 50 units for captions.list. captions.insert costs 400 units of the 10,000 a day, so a full
set (7 tracks) is 2,800: the uploaders only put the first tracks of SHORT_LANGS on a Short right away, the backfill
adds the rest with the quota left just before the daily reset.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import creds  # noqa: E402

CAPLOG = "captions-log.jsonl"
NAMES = {"en": "English", "it": "Italiano", "es": "Español", "pt": "Português", "de": "Deutsch", "fr": "Français",
         "hi": "हिन्दी", "ar": "العربية"}
ALL = ("en", "hi", "ar", "it", "es", "pt", "de")   # order of priority when the quota is short
SHORT_NOW = ("en", "hi", "ar")                     # uploaded with the Short itself


def have(vid: str) -> set[str]:
    return {e["lang"] for e in creds.events(CAPLOG) if e.get("vid") == vid}


def upload(yt, vid: str, lang: str, path: Path, ref: str = "", dry: bool = False) -> str:
    """One track. Returns "ok", "quota" (daily quota used up: stop for today) or "error"."""
    if dry:
        print(f"  DRY {vid} {lang}: {path.name}")
        return "ok"
    from googleapiclient.http import MediaFileUpload
    try:
        yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": lang,
                                                               "name": NAMES.get(lang, lang), "isDraft": False}},
                             media_body=MediaFileUpload(str(path), mimetype="application/octet-stream")).execute()
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "quotaExceeded" in msg or "dailyLimitExceeded" in msg:
            print(f"  {lang}: YouTube quota used up for today")
            return "quota"
        if "already exists" in msg.lower() or "captionExists" in msg:
            creds.append(CAPLOG, {"vid": vid, "lang": lang, "ref": ref, "at": int(time.time()), "note": "already there"})
            return "ok"
        print(f"  WARNING {lang} captions not uploaded: {type(e).__name__}: {msg[:160]}")
        return "error"
    creds.append(CAPLOG, {"vid": vid, "lang": lang, "ref": ref, "at": int(time.time())})
    print(f"  captions: {lang} uploaded")
    return "ok"


def tracks(d: Path, stem: str) -> dict[str, Path]:
    """{lang: path} of <stem>.srt (en) and <stem>.<lang>.srt in a folder."""
    out = {}
    for f in d.glob(f"{stem}*.srt"):
        rest = f.name[len(stem):-4]
        if rest == "":
            out["en"] = f
        elif re.fullmatch(r"\.[a-z]{2}", rest):
            out[rest[1:]] = f
    return out


def upload_set(yt, vid: str, files: dict[str, Path], langs=ALL, ref: str = "", dry: bool = False) -> str:
    """Uploads the tracks of `langs` that the video does not have yet, in that order. Returns "quota" if the
    quota ran out, else "ok"."""
    done = have(vid)
    for lang in langs:
        if lang in files and lang not in done:
            if upload(yt, vid, lang, files[lang], ref, dry) == "quota":
                return "quota"
    return "ok"

