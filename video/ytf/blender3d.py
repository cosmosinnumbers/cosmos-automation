"""3D scenes made with Blender, as a new scene type of the director (owner 08/12/2026: "integriamo Blender, Claude
scrive il codice delle animazioni: grafica avanzata, cambi di camera, angolazioni, cartoni di vari stili, realistico").

How it works (GitHub runners have no GPU: a 3 s Cycles scene takes ~4 minutes on CPU, too slow for the daily build):
  1. motion3d/ is the Blender code (bpy 5.x as a Python module): 5 parametric scenes (planet, scale, orbits, galaxy,
     warp), 6 camera moves, 4 looks (realistic, toon, clay, neon). Everything procedural, nothing downloaded.
  2. The workflow blender-library.yml renders a LIBRARY of clips without text, a few per run, and keeps them as
     assets of the release "b3d-library"; config/b3d-library.json lists them.
  3. At build time the director asks scene_for(sentence) whether a sentence can be shown in 3D (a planet, two bodies
     compared, the solar system, a galaxy, a trip across light-years) and if the library has a clip for it. The
     clip is downloaded, time-remapped to the slot and finished with the sentence's own words (overlay.compose):
     seconds instead of minutes, and no Blender in the daily build.
Every scene says "3D ANIMATION" on screen (brand rule: an illustration is never passed off as a photo).

Choice of the look: learned weight of each style (config/b3d-weights.json, written by motion3d/library.py learn
from the YouTube scores of the Shorts that used it) x Jev's fit for the sentence (when TYPESAFE_API_KEY is set) x a
recency penalty (rotation: never the same look twice in a row). Off switch: repo variable B3D_ENABLED=false.
"""
from __future__ import annotations

import json
import os
import random
import re
import zlib
from pathlib import Path

import requests

from common import ROOT

INDEX = ROOT / "config" / "b3d-library.json"
WEIGHTS = ROOT / "config" / "b3d-weights.json"
CACHE = Path(os.environ.get("B3D_CACHE", Path.home() / ".cache" / "b3d"))
REPO = os.environ.get("GITHUB_REPOSITORY", "cosmosinnumbers/cosmos-automation")
STYLES = ("realistic", "toon", "clay", "neon")
STYLE_TEXT = {   # what Jev judges for the fit with the sentence
    "realistic": "photoreal cinematic 3D render, dark space, soft glow, like a documentary",
    "toon": "flat cartoon with thick ink outlines and bright saturated colours, playful explainer",
    "clay": "soft matte clay-like 3D models, warm studio light, cute and tactile",
    "neon": "glowing neon wireframe hologram on black, futuristic synthwave data look",
}
BODY = re.compile(r"\b(mercury|venus|earth|moon|mars|jupiter|saturn|uranus|neptune|pluto|sun)(?:s|'s)?\b", re.I)
GALAXY = re.compile(r"\b(galax(y|ies)|milky way|andromeda|spiral arms?)\b", re.I)
SYSTEM = re.compile(r"\b(solar system|orbits?|orbiting|planets? (around|of) the sun)\b", re.I)
TRIP = re.compile(r"\b(light[- ]years?|light[- ]minutes?|light[- ]hours?)\b.*\b(away|travel|trip|journey|reach|"
                  r"fly|flying|would take|distance|across)\b|\b(travel|trip|journey|reach|fly|flying|would take)\b.*"
                  r"\blight[- ]years?\b", re.I)
COMPARE = re.compile(r"\b(times|bigger|larger|wider|smaller|across|fit|inside|diameter|size|compared)\b", re.I)


def enabled() -> bool:
    return os.environ.get("B3D_ENABLED") != "false" and os.environ.get("MOTION_DISABLED") != "1"


def _load(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def clips() -> list[dict]:
    return _load(INDEX, {}).get("clips", [])


def scene_for(text: str) -> dict | None:
    """What 3D scene shows this sentence: {scene, body, bodies} or None. The words on screen come from the sentence."""
    low = text.lower()
    bodies = list(dict.fromkeys(m.group(1).lower() for m in BODY.finditer(text)))
    if "moon" in bodies and not re.search(r"\b(the|our|earth's) moon\b", low):
        bodies.remove("moon")   # "a moon of Saturn", "moons": not our Moon
    if "sun" in bodies and not re.search(r"\b(the|our) sun\b", low):
        bodies.remove("sun")
    if GALAXY.search(text):
        return {"scene": "galaxy", "body": "", "bodies": []}
    if TRIP.search(text):
        return {"scene": "warp", "body": bodies[0] if bodies else "", "bodies": []}
    if SYSTEM.search(text) and (bodies or "solar system" in low):
        return {"scene": "orbits", "body": next((b for b in bodies if b not in ("sun", "moon", "pluto")), ""),
                "bodies": []}
    if len(bodies) >= 2 and COMPARE.search(text):
        return {"scene": "scale", "body": "", "bodies": sorted(bodies[:3])}
    if bodies:
        return {"scene": "planet", "body": bodies[0], "bodies": []}
    return None


def _match(c: dict, want: dict, orient: str) -> bool:
    if c.get("orient") != orient or c.get("scene") != want["scene"]:
        return False
    if want["scene"] == "scale":
        return set(c.get("bodies", [])) == set(want["bodies"])
    if want["scene"] in ("planet",):
        return c.get("body") == want["body"]
    if want["scene"] in ("orbits", "warp"):   # a highlighted / destination body if we have it, else any
        return c.get("body", "") in (want["body"], "")
    return True


def candidates(want: dict, orient: str = "p") -> list[dict]:
    cs = [c for c in clips() if _match(c, want, orient)]
    if want["scene"] in ("orbits", "warp") and any(c.get("body") == want["body"] for c in cs):
        cs = [c for c in cs if c.get("body") == want["body"]]
    return cs


def available(text: str, orient: str = "p") -> dict | None:
    """The 3D scene of the sentence if the library can show it now, else None."""
    if not enabled():
        return None
    want = scene_for(text)
    if not want:
        return None
    if candidates(want, orient):
        return want
    # no clip for the best scene yet (library still filling): the hero shot of the first body named, if we have it
    m = BODY.search(text)
    alt = {"scene": "planet", "body": m.group(1).lower(), "bodies": []} if m else None
    if alt and alt != want and candidates(alt, orient):
        return alt
    return None


def use_probability() -> float:
    """How often a Short that could have a 3D scene gets one (learned; starts at 0.7 so both arms are measured)."""
    return float(_load(WEIGHTS, {}).get("use_p", 0.7))


def choose(want: dict, sentence: str, orient: str = "p", recent: dict | None = None, vid: str = "") -> dict | None:
    """Pick the clip: learned style weight x Jev fit x rotation penalty. Returns the clip entry or None."""
    cs = candidates(want, orient)
    if not cs:
        return None
    w = _load(WEIGHTS, {}).get("styles", {})
    recent = recent or {}
    styles = sorted({c["style"] for c in cs})
    fit = None
    if len(styles) > 1:
        try:
            import jev
            if jev.available():
                fit = jev.score_items([f"Sentence: {sentence}\nLook: {STYLE_TEXT.get(s, s)}" for s in styles],
                                      "How well does this 3D animation LOOK fit the sentence of a space Short and stop a "
                                      "scrolling viewer? Consider tone (serious science vs playful), the object shown "
                                      "and what would look striking on a phone.",
                                      ["poor fit", "weak", "ok", "good", "perfect fit"], purpose="b3d-style")
        except Exception:  # noqa: BLE001 - Jev is optional, the rotation decides without it
            fit = None
    rnd = random.Random(zlib.crc32(f"{vid}:{sentence}".encode()))

    def score(s: str, k: int) -> float:
        learned = float(w.get(s, {}).get("mean", 1.0))
        j = fit[k] if fit else 0.5
        return learned * (0.6 + 0.8 * j) / (1 + 0.5 * recent.get(f"b3d:{s}", 0)) + rnd.uniform(0, 0.05)

    best = max(enumerate(styles), key=lambda kv: score(kv[1], kv[0]))[1]
    pool = [c for c in cs if c["style"] == best]
    pool.sort(key=lambda c: (recent.get(f"cam:{c.get('camera', '')}", 0), zlib.crc32(f"{vid}{c['key']}".encode())))
    return pool[0]


def fetch(clip: dict) -> Path | None:
    """The clip file, from the local cache or the release b3d-library. None on any problem."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / clip["asset"]
    if out.exists() and out.stat().st_size > 10_000:
        return out
    local = ROOT / "build" / "b3d" / clip["asset"]   # just rendered in this run (library workflow / tests)
    if local.exists():
        return local
    url = f"https://github.com/{REPO}/releases/download/{_load(INDEX, {}).get('release', 'b3d-library')}/{clip['asset']}"
    try:
        r = requests.get(url, timeout=120)
        if r.status_code != 200 or len(r.content) < 10_000:
            print(f"  b3d: download {clip['asset']} HTTP {r.status_code}")
            return None
        out.write_bytes(r.content)
        return out
    except requests.RequestException as e:
        print("  b3d: download failed", type(e).__name__)
        return None


def fetch_track(clip: dict) -> list:
    """Screen track of the clip's subject (written by render3d next to the clip), [] if the clip has none."""
    if not clip.get("track"):
        return []
    name = clip["asset"][:-4] + ".json"
    for path in (CACHE / name, ROOT / "build" / "b3d" / name):
        if path.exists():
            return _load(path, {}).get("track", [])
    url = f"https://github.com/{REPO}/releases/download/{_load(INDEX, {}).get('release', 'b3d-library')}/{name}"
    try:
        r = requests.get(url, timeout=60)
        if r.status_code == 200:
            CACHE.mkdir(parents=True, exist_ok=True)
            (CACHE / name).write_bytes(r.content)
            return r.json().get("track", [])
    except (requests.RequestException, ValueError):
        pass
    return []


def render_jobs(jobs: list[dict]) -> dict[str, bool]:
    """Jobs of effect b3d_*: props carry `clip` (library key) + title/sub/frames/size. Never raises."""
    import sys
    sys.path.insert(0, str(ROOT / "motion3d"))
    try:
        import overlay
    except ImportError as e:
        print("  b3d: overlay missing", e)
        return {}
    by_key = {c["key"]: c for c in clips()}
    done = {}
    for j in jobs:
        p = j["props"]
        c = by_key.get(p.get("clip", ""))
        raw = fetch(c) if c else None
        if not raw:
            print(f"  b3d: {j['effect']} skipped (no clip)")
            continue
        track = fetch_track(c)
        try:
            overlay.compose(raw, Path(j["out"]), {**p, "style": c["style"]}, track)
            done[j["out"]] = True
            print(f"  b3d: {j['effect']} {c['key']}")
        except Exception as e:  # noqa: BLE001 - the footage stays if a 3D scene fails
            print(f"  b3d: {j['effect']} FAILED {type(e).__name__}: {e}"[:300])
    return done
