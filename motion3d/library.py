"""The 3D clip library: which clips to render next, the index, and what the data says about the looks.

  python motion3d/library.py plan [--n 8]                 next clips to render (JSON, no Blender needed)
  python motion3d/library.py build [--n 8] [--budget 35]  render them (needs bpy) into build/b3d/ + manifest.json
  python motion3d/library.py index                        merge build/b3d/manifest.json into config/b3d-library.json
                                                          (run after the clips are uploaded to the release)
  python motion3d/library.py learn [--dry-run]            YouTube scores of Shorts with / without a 3D scene and per
                                                          look -> config/b3d-weights.json + reports/b3d-<date>.md

Plan: coverage first (every scene/body gets clips in different looks and camera moves, vertical first, then 16:9
for the long videos). At MAX_CLIPS the library never stops (owner 08/12/2026): every run replaces the clips that do
worst (per-clip YouTube score < 0.9 after 2+ Shorts, then clips never used for 21 days, then the oldest) with new
variants of the same subject, in the look the data prefers, with a new seed (light, bands, arms) and camera move. Clips: 4 s (120 frames) vertical, 5 s 16:9,
no text (the title is added per video). Learn: success of a look = mean YouTube score (views and % viewed over the
median, tools/experiments.scored_shorts) of the Shorts that used it, shrunk ((sum + 2) / (n + 2)); use_p (how
often a Short that could have a 3D scene gets one) moves by 0.1 when Shorts with 3D score >= 15% better or worse
than those without (n >= 4 each), kept within 0.3-0.95 so both arms stay measured.
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INDEX = ROOT / "config" / "b3d-library.json"
WEIGHTS = ROOT / "config" / "b3d-weights.json"
FX = ROOT / "logs" / "fx-history.jsonl"
OUT = ROOT / "build" / "b3d"
STYLES = ("realistic", "toon", "clay", "neon")
MOVES = ("dolly_in", "orbit", "crane", "dutch_push", "whip_settle", "pullback")
CAMS = {"planet": MOVES, "scale": ("pullback",), "orbits": ("crane", "orbit", "dolly_in"),
        "galaxy": ("crane", "orbit", "dutch_push"), "warp": ("rush",)}
# most useful first: the bodies our stories talk about most
TARGETS = ([("planet", b, ()) for b in ("earth", "mars", "jupiter", "saturn", "moon", "sun", "venus", "neptune",
                                         "uranus", "mercury", "pluto")]
           + [("scale", "", tuple(sorted(x))) for x in (("earth", "moon"), ("earth", "jupiter"), ("earth", "sun"),
                                                       ("earth", "mars"), ("jupiter", "sun"), ("earth", "neptune"),
                                                       ("earth", "venus"), ("earth", "saturn"))]
           + [("orbits", b, ()) for b in ("", "earth", "mars", "jupiter", "saturn")]
           + [("galaxy", "", ()), ("warp", "", ()), ("warp", "earth", ())])
LANDSCAPE = ("planet", "scale", "galaxy", "orbits")
MAX_CLIPS = 260


def jl(path: Path) -> list[dict]:
    out = []
    if path.exists():
        for ln in path.read_text("utf-8").splitlines():
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
    return out


def jload(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def key(scene, body, bodies, style, cam, orient, seed) -> str:
    return f"{scene}-{body or '+'.join(bodies) or 'any'}-{style}-{cam}-{orient}-{seed}"


def job_for(scene, body, bodies, style, cam, orient, seed) -> dict:
    k = key(scene, body, bodies, style, cam, orient, seed)
    w, h, frames = (1080, 1920, 120) if orient == "p" else (1920, 1080, 150)
    return {"effect": f"b3d_{scene}", "out": str(OUT / f"{k}.mp4"), "key": k,
            "meta": {"key": k, "scene": scene, "body": body, "bodies": list(bodies), "style": style, "camera": cam,
                     "orient": orient, "frames": frames, "seed": seed, "asset": f"{k}.mp4"},
            "props": {"width": w, "height": h, "fps": 30, "frames": frames, "style": style, "camera": cam,
                      "body": body, "bodies": list(bodies), "seed": seed, "quality": "library"}}


def retire_order(have: list[dict], wts: dict, today: date) -> list[dict]:
    """Clips to replace first: proven losers, then unused for 21 days, then the oldest."""
    per = wts.get("clips", {})

    def rank(c):
        d = per.get(c.get("key", ""), {})
        if d.get("n", 0) >= 2 and d.get("mean", 1.0) < 0.9:
            return (0, d["mean"], c.get("rendered", ""))
        old = c.get("rendered", "") <= (today - timedelta(days=21)).isoformat()
        if not d and old:
            return (1, 0.0, c.get("rendered", ""))
        return (2, 0.0, c.get("rendered", ""))
    return sorted(have, key=rank)


def replacements(n: int, have: list[dict], wts: dict, today: date) -> list[dict]:
    styles = wts.get("styles", {})
    jobs = []
    for old in retire_order(have, wts, today)[:n]:
        scene, body, bodies = old["scene"], old.get("body", ""), tuple(old.get("bodies", []))
        mine = [c for c in have if c["scene"] == scene and c.get("body", "") == body
                and tuple(c.get("bodies", [])) == bodies and c["orient"] == old["orient"] and c["key"] != old["key"]]
        # the look the data prefers, the least represented among the good ones (exploration stays: 1 in 4 any look)
        good = sorted(STYLES, key=lambda s_: -float(styles.get(s_, {}).get("mean", 1.0)))
        pool = good[:2] if zlib.crc32(old["key"].encode()) % 4 else list(STYLES)
        style = min(pool, key=lambda s_: (sum(c["style"] == s_ for c in mine), good.index(s_)))
        cams = CAMS[scene]
        cam = min(cams, key=lambda c_: (sum(m.get("camera") == c_ for m in mine), zlib.crc32(f"{old['key']}{c_}".encode())))
        seed = zlib.crc32(f"{old['key']}{today.isoformat()}".encode()) % 997
        j = job_for(scene, body, bodies, style, cam, old["orient"], seed)
        if j["key"] == old["key"] or any(c["key"] == j["key"] for c in have):
            continue
        j["meta"]["replaces"] = old["key"]
        jobs.append(j)
    return jobs


def plan(n: int = 8, index: dict | None = None, weights: dict | None = None, today: date | None = None) -> list[dict]:
    idx = index if index is not None else jload(INDEX, {"clips": []})
    have = list(idx.get("clips", []))
    wts = weights if weights is not None else jload(WEIGHTS, {})
    if len(have) >= MAX_CLIPS:
        return replacements(n, have, wts, today or date.today())
    w = wts.get("styles", {})
    jobs = []
    for _ in range(n):
        best = None
        for ti, (scene, body, bodies) in enumerate(TARGETS):
            for orient in ("p", "l"):
                if orient == "l" and scene not in LANDSCAPE:
                    continue
                mine = [c for c in have if c["scene"] == scene and c.get("body", "") == body
                        and tuple(c.get("bodies", [])) == bodies and c["orient"] == orient]
                # vertical first: a 16:9 clip waits until its vertical twin has 2 clips
                rank = (len(mine) + (2 if orient == "l" else 0), ti)
                if best is None or rank < best[0]:
                    best = (rank, scene, body, bodies, orient, mine)
        _, scene, body, bodies, orient, mine = best
        used = {s: sum(c["style"] == s for c in mine) for s in STYLES}
        glob = {s: sum(c["style"] == s for c in have) for s in STYLES}   # every look gets seen early
        style = min(STYLES, key=lambda s: (used[s], -float(w.get(s, {}).get("mean", 1.0)), glob[s], STYLES.index(s)))
        cams = CAMS[scene]
        cu = {c: sum(m.get("camera") == c for m in mine) for c in cams}
        cam = min(cams, key=lambda c: (cu[c], zlib.crc32(f"{scene}{body}{style}{c}".encode())))
        seed = zlib.crc32(f"{scene}{body}{bodies}{style}{cam}{orient}{len(mine)}".encode()) % 997
        j = job_for(scene, body, bodies, style, cam, orient, seed)
        jobs.append(j)
        have.append(j["meta"])
    return jobs


def build(n: int, budget_min: float) -> list[dict]:
    """Render the planned clips one by one (a Blender crash costs one clip), stop at the time budget."""
    OUT.mkdir(parents=True, exist_ok=True)
    man_path = OUT / "manifest.json"
    manifest = jload(man_path, [])
    t0 = time.time()
    for j in plan(n):
        if (time.time() - t0) / 60 > budget_min:
            print("budget reached")
            break
        jf = OUT / "job.json"
        jf.write_text(json.dumps([{k: j[k] for k in ("effect", "out", "props")}]), "utf-8")
        r = subprocess.run([sys.executable, str(HERE / "render3d.py"), str(jf)], capture_output=True, text=True,
                           timeout=int(budget_min * 60) + 900)
        line = next((ln for ln in r.stdout.splitlines() if ln.startswith("{")), "")
        try:
            res = json.loads(line)
        except ValueError:
            res = {"fail": j["out"], "error": (r.stderr or "")[-300:]}
        if res.get("ok") and Path(j["out"]).exists():
            manifest.append({**j["meta"], "rendered": date.today().isoformat(), "s": res.get("s"),
                             "track": Path(j["out"]).with_suffix(".json").exists()})
            print(f"ok {j['key']} {res.get('s')} s", flush=True)
        else:
            print(f"FAILED {j['key']}: {res.get('error', '')[:300]}", flush=True)
        man_path.write_text(json.dumps(manifest, indent=1), "utf-8")
    return manifest


def merge_index() -> int:
    manifest = jload(OUT / "manifest.json", [])
    idx = jload(INDEX, {"release": "b3d-library", "clips": []})
    keys = {c["key"] for c in idx["clips"]}
    new = [m for m in manifest if m["key"] not in keys and (OUT / m["asset"]).exists()]
    gone = {m["replaces"] for m in new if m.get("replaces")}
    retired = [c for c in idx["clips"] if c["key"] in gone]
    idx["clips"] = [c for c in idx["clips"] if c["key"] not in gone] + [{k: v for k, v in m.items() if k != "replaces"}
                                                                       for m in new]
    # assets of the replaced clips: deleted from the release by the workflow after the index is pushed
    (OUT / "retired.txt").write_text("".join(f"{c['asset']}\n{c['asset'][:-4]}.json\n" for c in retired), "utf-8")
    idx["updated"] = date.today().isoformat()
    INDEX.write_text(json.dumps(idx, indent=1) + "\n", "utf-8")
    return len(new)


# ---------- learning ----------
def learn(today: date, dry: bool = False) -> dict:
    sys.path.insert(0, str(ROOT / "tools"))
    import experiments
    rows = experiments.scored_shorts(today)
    since = today - timedelta(days=45)
    rows = [r for r in rows if r.get("ref") and r["published"] >= since.isoformat()]
    fx = {e["id"]: e.get("effects", []) for e in jl(FX) if e.get("kind") == "short"}
    styles: dict[str, list[float]] = {}
    per_clip: dict[str, list[float]] = {}
    with3d, without = [], []
    for r in rows:
        eff = fx.get(r["ref"])
        if eff is None:
            continue
        st = [e.split(":", 1)[1] for e in eff if e.startswith("b3d:")]
        (with3d if st else without).append(r["score"])
        for s in st:
            styles.setdefault(s, []).append(r["score"])
        for e in eff:
            if e.startswith("clip:"):
                per_clip.setdefault(e[5:], []).append(r["score"])
    old = jload(WEIGHTS, {})
    use_p = float(old.get("use_p", 0.7))
    verdict = "pochi dati"
    if len(with3d) >= 4 and len(without) >= 4:
        a, b = statistics.mean(with3d), statistics.mean(without)
        if a >= b * 1.15:
            use_p, verdict = min(0.95, use_p + 0.1), f"3D meglio ({a:.2f} vs {b:.2f}): più scene 3D"
        elif a <= b * 0.85:
            use_p, verdict = max(0.3, use_p - 0.1), f"3D peggio ({a:.2f} vs {b:.2f}): meno scene 3D"
        else:
            verdict = f"pari ({a:.2f} vs {b:.2f})"
    state = {"updated": today.isoformat(), "use_p": round(use_p, 2), "verdict": verdict,
             "n_with": len(with3d), "n_without": len(without),
             "styles": {s: {"n": len(v), "mean": round((sum(v) + 2) / (len(v) + 2), 3)} for s, v in styles.items()},
             "clips": {k: {"n": len(v), "mean": round(statistics.mean(v), 3)} for k, v in per_clip.items()}}
    if not dry:
        WEIGHTS.write_text(json.dumps(state, indent=1) + "\n", "utf-8")
        rep = ROOT / "reports" / f"b3d-{today.isoformat()}.md"
        lines = [f"# Scene 3D (Blender), {today.isoformat()}", "",
                 f"- Short con scena 3D: {len(with3d)}, senza: {len(without)} (ultimi 45 giorni, punteggio YouTube)",
                 f"- Esito: {verdict}. Probabilità di usare il 3D quando si può: {use_p:.2f}",
                 f"- Clip in libreria: {len(jload(INDEX, {}).get('clips', []))}", "", "| Look | Short | Punteggio |",
                 "|---|---|---|"]
        lines += [f"| {s} | {v['n']} | {v['mean']} |" for s, v in sorted(state["styles"].items())]
        rep.write_text("\n".join(lines) + "\n", "utf-8")
    return state


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else "plan"
    n = int(a[a.index("--n") + 1]) if "--n" in a else 8
    if cmd == "plan":
        print(json.dumps([j["meta"] for j in plan(n)], indent=1))
    elif cmd == "build":
        budget = float(a[a.index("--budget") + 1]) if "--budget" in a else 35.0
        m = build(n, budget)
        print(f"{len(m)} clips in build/b3d")
    elif cmd == "index":
        print(f"{merge_index()} new clips in the index")
    elif cmd == "learn":
        print(json.dumps(learn(date.today(), "--dry-run" in a), indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
