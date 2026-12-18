"""Custom thumbnail on our YouTube Shorts (owner 18/12/2026, screenshot of the Shorts tab: "troppo brutte").

Without a thumbnail YouTube shows a frame it picks itself: half a caption ("conditions, the peak"), a collage of
screenshots, a chart. Now every Short gets the same cover as the Reels (tools/reel_cover.py: the best photo of the
clip, full screen, the key number in amber), set with thumbnails.set (50 units) once YouTube has processed the
video: on a Short an earlier call may not be applied.

  python tools/yt_short_thumb.py --last 20 [--dry-run]     the last N Shorts of logs/youtube-publish-log.jsonl
  python tools/yt_short_thumb.py --tag c1217-ess-clip-a     one Short (its release)
  python tools/yt_short_thumb.py --force ...                again, even if logs/youtube-thumbs-log.jsonl has it

yt_short_upload.py calls set_cover() right after each upload. Never raises from set_cover(): a thumbnail must
never fail an upload. Credentials: secret YOUTUBE_TOKEN_JSON, never printed.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import creds  # noqa: E402
import reel_cover  # noqa: E402

LOG = "youtube-thumbs-log.jsonl"
REPO = os.environ.get("GITHUB_REPOSITORY", "cosmosinnumbers/cosmos-automation")


def processed(yt, vid: str, wait: int = 900) -> bool:
    """True once YouTube has processed the video (polls up to `wait` seconds)."""
    end = time.time() + wait
    while True:
        try:
            it = yt.videos().list(part="processingDetails,status", id=vid).execute().get("items", [])
        except Exception as e:  # noqa: BLE001
            print(f"  thumb: status check failed ({type(e).__name__})")
            it = []
        st = (it[0].get("processingDetails", {}).get("processingStatus") if it else None) or ""
        if st == "succeeded" or (it and it[0].get("status", {}).get("uploadStatus") == "processed"):
            return True
        if st in ("failed", "terminated") or time.time() > end:
            print(f"  thumb: {vid} not processed ({st or 'unknown'})")
            return False
        time.sleep(30)


def set_cover(yt, vid: str, mp4: str | Path, title: str, ref: str = "", wait: int = 900) -> bool:
    """Build the cover of this Short and set it as its YouTube thumbnail. Never raises."""
    try:
        from googleapiclient.http import MediaFileUpload
        jpg = Path(tempfile.gettempdir()) / f"ytthumb-{vid}.jpg"
        reel_cover.build(str(mp4), title, jpg)
        if not processed(yt, vid, wait):
            return False
        for attempt in (1, 2):
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(jpg), mimetype="image/jpeg")).execute()
                break
            except Exception as e:  # noqa: BLE001
                msg = f"{type(e).__name__}: {str(e)[:160]}"
                if attempt == 2 or "uploadRateLimitExceeded" in msg or "forbidden" in msg.lower():
                    print(f"  thumb: not set on {vid}: {msg}")
                    return False
                time.sleep(20)
        creds.append(LOG, {"p": "youtube", "k": "short-thumb", "at": int(time.time()), "id": vid, "ref": ref})
        print(f"  thumbnail set: {vid} ({ref})")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  thumb: failed ({type(e).__name__}: {str(e)[:160]})")
        return False


def client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    info = json.loads(os.environ.get("YOUTUBE_TOKEN_JSON") or (creds.LOCAL_SECRETS / "token.json").read_text("utf-8"))
    creds.mask(info)
    return build("youtube", "v3", credentials=Credentials.from_authorized_user_info(info), cache_discovery=False)


def fetch(ref: str, d: Path) -> tuple[Path, str] | None:
    """The Short's mp4 (never the _social variant) and its title, from the release `ref`."""
    r = subprocess.run(["gh", "release", "download", ref, "--repo", REPO, "-p", "*.mp4", "-p", "upload.md", "-D", str(d)],
                       capture_output=True, text=True)
    if r.returncode:
        print(f"  {ref}: release not downloaded ({r.stderr.strip()[:120]})")
        return None
    mp4 = next((p for p in d.glob("*.mp4") if not p.name.endswith("_social.mp4")), None)
    md = (d / "upload.md").read_text("utf-8") if (d / "upload.md").exists() else ""
    m = re.search(r"^## Title\s*\n+(.+)", md, re.M)
    return (mp4, m.group(1).strip()) if mp4 and m else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    dry, force = "--dry-run" in a, "--force" in a
    last = int(a[a.index("--last") + 1]) if "--last" in a else 20
    tag = a[a.index("--tag") + 1] if "--tag" in a else None
    shorts = [e for e in creds.events("youtube-publish-log.jsonl") if e.get("k") == "short" and e.get("id")]
    if tag:
        shorts = [e for e in shorts if e.get("ref") == tag]
    else:
        shorts = shorts[-last:]
    done = {e.get("id") for e in creds.events(LOG)}
    todo = [e for e in shorts if force or e["id"] not in done]
    print(f"{len(todo)} Shorts to cover ({len(shorts) - len(todo)} already done)")
    yt = None if dry else client()
    ok = 0
    for e in reversed(todo):          # newest first: they are the ones people see in the Shorts tab
        with tempfile.TemporaryDirectory() as d:
            got = fetch(e["ref"], Path(d))
            if not got:
                continue
            mp4, title = got
            if dry:
                out = reel_cover.build(str(mp4), title, Path("out") / "thumbs" / f"{e['ref']}.jpg")
                print(f"  DRY {e['id']} {e['ref']}: {out}")
                continue
            ok += set_cover(yt, e["id"], mp4, title, e["ref"], wait=60)
    print(f"done: {ok} thumbnails set")


if __name__ == "__main__":
    main()
