"""Caption tracks for the videos already on the channel (owner 02/12/2026: Hindi and Arabic "also on the videos
already published"; 26/10/2026: several languages on every video).

  python tools/captions_backfill.py [--max 20] [--only <videoId,...>] [--langs en,hi,ar,...] [--force] [--dry-run]

For every video of logs/youtube-publish-log.jsonl (long videos first, then Shorts newest first), English, Hindi
and Arabic on all of them first, then Italian, Spanish, Portuguese and German:
  1. the tracks it already has: logs/captions-log.jsonl; long videos (their tracks were not logged before
     02/12/2026) are asked once with captions.list (50 units) and the answer is logged;
  2. the English .srt of its release (lf-<id>/<id>.srt, <tag>/<tag>.srt). Shorts released before 02/12/2026 have
     none: it is made from the narration in short.yaml spread over the video length (tools/captions_fmt.py) and
     added to the release;
  3. the missing languages translated by tools/srt_translate.py (free writers) and added to the release;
  4. captions.insert in the order of yt_captions.ALL, at most --max tracks (400 units each), stopping when the
     quota runs out.
Timing: the daily quota resets at midnight Pacific time (09:00 in Italy in winter). The workflow runs at 06:30 UTC,
in the last hours of the quota day, so it only spends what the day's uploads left. Without --force it does nothing
outside 20:00-23:59 Pacific (a late GitHub cron must never eat the next day's quota before the Short uploads).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import captions_fmt  # noqa: E402
import creds  # noqa: E402
import yt_captions  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "cosmosinnumbers/cosmos-automation")
DRY = "--dry-run" in sys.argv
TAIL = {"a": 3.9, "b": 3.9, "c": 3.5}   # closing card after the voice (director CTA / clip end card)


def arg(name: str, default: str = "") -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def videos() -> list[dict]:
    """[{vid, ref, kind}] long videos first, then Shorts newest first; one entry per videoId."""
    seen, longs, shorts = set(), [], []
    for e in reversed(creds.events("youtube-publish-log.jsonl")):
        vid, ref = e.get("id"), e.get("ref", "")
        # "found on the channel": the title matched an older video (a1201 = the a1129 upload), its short.yaml
        # would caption the wrong video
        if not vid or vid in seen or not ref or "found on the channel" in e.get("note", ""):
            continue
        seen.add(vid)
        (longs if e.get("k") == "long" else shorts).append({"vid": vid, "ref": ref, "kind": e.get("k", "short")})
    return longs + shorts


def gh_json(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def download(tag: str, pattern: str, d: Path) -> None:
    subprocess.run(["gh", "release", "download", tag, "--repo", REPO, "-p", pattern, "-D", str(d), "--clobber"],
                   capture_output=True, text=True)


def keep(tag: str, files: list[Path]) -> None:
    """New .srt files go to the release, so the next run (and the phone) has them."""
    if files and not DRY:
        r = subprocess.run(["gh", "release", "upload", tag, "--repo", REPO, "--clobber", *map(str, files)],
                           capture_output=True, text=True)
        if r.returncode:
            print(f"  release upload failed: {r.stderr.strip()[:200]}")


def duration(yt, vid: str) -> float:
    items = yt.videos().list(part="contentDetails", id=vid).execute().get("items", [])
    if not items:
        return 0.0
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", items[0]["contentDetails"]["duration"])
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


def english(yt, v: dict, d: Path) -> Path | None:
    tag = v["ref"]
    stem = tag[3:] if tag.startswith("lf-") else tag
    download(tag, "*.srt", d)
    en = d / f"{stem}.srt"
    if en.exists():
        return en
    if v["kind"] == "long":
        return None
    download(tag, "short.yaml", d)
    y = d / "short.yaml"
    if not y.exists():
        print(f"  {tag}: no short.yaml in the release")
        return None
    import yaml
    text = (yaml.safe_load(y.read_text("utf-8")) or {}).get("narration", "")
    total = duration(yt, v["vid"])
    if not text or total < 5:
        return None
    srt = captions_fmt.even_srt(text, total - TAIL.get(tag[:1], 3.5))
    en.write_text(srt, "utf-8")
    keep(tag, [en])
    print(f"  {tag}: English .srt made from short.yaml ({total:.0f} s)")
    return en


def already_on(yt, vid: str, ref: str) -> set[str]:
    """Tracks on the video now (captions.list, 50 units), logged so it is asked only once."""
    have = yt_captions.have(vid)
    if have:
        return have
    try:
        items = yt.captions().list(part="snippet", videoId=vid).execute().get("items", [])
    except Exception as e:  # noqa: BLE001
        print(f"  captions.list failed: {type(e).__name__}: {str(e)[:120]}")
        return have
    for it in items:
        sn = it["snippet"]
        if sn.get("trackKind") != "asr":
            lang = sn["language"].split("-")[0]
            if lang not in have and not DRY:
                creds.append(yt_captions.CAPLOG, {"vid": vid, "lang": lang, "ref": ref, "at": int(time.time()),
                                                  "note": "on the channel"})
            have.add(lang)
    return have


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    la = datetime.now(ZoneInfo("America/Los_Angeles"))
    if "--force" not in sys.argv and la.hour < 20:
        print(f"{la:%H:%M} Pacific: too early in the quota day (backfill runs 20:00-23:59 Pacific). Nothing done.")
        return
    budget = int(arg("--max", "20"))
    langs = [x for x in arg("--langs", ",".join(yt_captions.ALL)).split(",") if x]
    only = set(filter(None, arg("--only").split(",")))
    import srt_translate
    from yt_long_upload import youtube
    yt = youtube()
    # the owner's new languages first on every video, then the rest of the set
    groups = [[x for x in langs if x in ("en", "hi", "ar")], [x for x in langs if x not in ("en", "hi", "ar")]]
    for group, v in [(g, v) for g in groups if g for v in videos()]:
        if only and v["vid"] not in only:
            continue
        if budget <= 0:
            break
        have = already_on(yt, v["vid"], v["ref"]) if v["kind"] == "long" else yt_captions.have(v["vid"])
        missing = [x for x in group if x not in have]
        if not missing:
            continue
        print(f"{v['ref']} ({v['vid']}): missing {','.join(missing)}")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            en = english(yt, v, d)
            if not en:
                print("  no English captions to start from: skipped")
                continue
            stem = en.name[:-4]
            made = []
            for lang in missing:
                if lang == "en" or (d / f"{stem}.{lang}.srt").exists():
                    continue
                tr = srt_translate.translate_srt(en.read_text("utf-8"), lang, attempts=1)
                if tr:
                    p = d / f"{stem}.{lang}.srt"
                    p.write_text(tr, "utf-8")
                    made.append(p)
            keep(v["ref"], made)
            files = yt_captions.tracks(d, stem)
            todo = [x for x in missing if x in files][:budget]
            if yt_captions.upload_set(yt, v["vid"], files, langs=todo, ref=v["ref"], dry=DRY) == "quota":
                print("quota used up: stop for today")
                return
            budget -= len(todo)
    print(f"done, {budget} tracks of budget left")


if __name__ == "__main__":
    main()
