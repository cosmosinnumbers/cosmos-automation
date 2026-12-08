"""3D scenes from the Blender library: which sentence gets which scene, the library plan, the director slot, the
finishing of a clip (no Blender needed for any of this) and the learning of the looks."""
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "video" / "ytf"))
sys.path.insert(0, str(ROOT / "motion3d"))
import blender3d  # noqa: E402
import director  # noqa: E402
import library  # noqa: E402
import overlay  # noqa: E402

from test_director import timings  # noqa: E402


def test_scene_for():
    assert blender3d.scene_for("Jupiter is the biggest planet.") == {"scene": "planet", "body": "jupiter", "bodies": []}
    s = blender3d.scene_for("You could fit 1,321 Earths inside Jupiter.")
    assert s["scene"] == "scale" and s["bodies"] == ["earth", "jupiter"]
    assert blender3d.scene_for("Andromeda is a galaxy 2.5 million light-years away.")["scene"] == "galaxy"
    assert blender3d.scene_for("At light speed the trip would take 4.2 light-years.")["scene"] == "warp"
    assert blender3d.scene_for("Mars orbits the Sun every 687 days.")["scene"] == "orbits"
    assert blender3d.scene_for("A moon of Saturn hides an ocean.")["body"] == "saturn"   # not our Moon
    assert blender3d.scene_for("The telescope found a new comet.") is None


def _lib(tmp_path, monkeypatch, clips):
    idx = tmp_path / "b3d-library.json"
    idx.write_text(json.dumps({"release": "b3d-library", "clips": clips}))
    monkeypatch.setattr(blender3d, "INDEX", idx)
    monkeypatch.setattr(blender3d, "WEIGHTS", tmp_path / "w.json")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)


def clip(scene, body="", bodies=(), style="realistic", cam="orbit", orient="p"):
    k = library.key(scene, body, bodies, style, cam, orient, 1)
    return {"key": k, "scene": scene, "body": body, "bodies": list(bodies), "style": style, "camera": cam,
            "orient": orient, "frames": 120, "asset": k + ".mp4"}


def test_available_needs_a_clip(tmp_path, monkeypatch):
    _lib(tmp_path, monkeypatch, [clip("planet", "mars")])
    assert blender3d.available("Mars has the tallest volcano.") is not None
    assert blender3d.available("Jupiter has a storm.") is None            # no Jupiter clip yet
    assert blender3d.available("Mars has the tallest volcano.", "l") is None   # no 16:9 clip


def test_choose_prefers_learned_look_and_rotates(tmp_path, monkeypatch):
    _lib(tmp_path, monkeypatch, [clip("planet", "mars", style="toon"), clip("planet", "mars", style="neon")])
    (tmp_path / "w.json").write_text(json.dumps({"styles": {"neon": {"mean": 1.6}, "toon": {"mean": 0.9}}}))
    want = blender3d.scene_for("Mars is red.")
    assert blender3d.choose(want, "Mars is red.")["style"] == "neon"
    # used 3 times in the last videos: the other look gets its turn
    assert blender3d.choose(want, "Mars is red.", recent={"b3d:neon": 6})["style"] == "toon"


def test_director_places_one_3d_scene(tmp_path, monkeypatch):
    _lib(tmp_path, monkeypatch, [clip("planet", "jupiter", style="clay", cam="crane")])
    (tmp_path / "w.json").write_text(json.dumps({"use_p": 1.0}))
    txt = ["NASA will fly past Europa 49 times.", "The shell could be 15 to 25 kilometers thick.",
           "Its parent planet Jupiter is a giant made mostly of hydrogen gas.", "Europa Clipper uses solar power.",
           "But the surface is young, and that is the surprising part.", "It arrives in 2030 after a long cruise."]
    tm = timings(txt)
    p = director.plan_short({"sources_full": []}, tm, rot=director.Rotation("x1"))
    b3d = [i for i in p["inserts"] if i["effect"].startswith("b3d_")]
    assert len(b3d) == 1 and b3d[0]["effect"] == "b3d_planet"
    assert b3d[0]["props"]["title"] == "JUPITER" and b3d[0]["props"]["style"] == "clay"
    assert any(k == "whoosh" for t, k in p["events"] if abs(t - b3d[0]["t0"]) < 0.01)
    monkeypatch.setenv("B3D_ENABLED", "false")
    p = director.plan_short({"sources_full": []}, tm, rot=director.Rotation("x1"))
    assert not [i for i in p["inserts"] if i["effect"].startswith("b3d_")]


def test_library_plan_covers_targets_and_looks():
    jobs = library.plan(8, index={"clips": []}, weights={})
    metas = [j["meta"] for j in jobs]
    assert len({m["key"] for m in metas}) == 8
    assert len({m["style"] for m in metas}) == 4            # every look early
    assert all(m["orient"] == "p" for m in metas)            # vertical first
    assert metas[0]["scene"] == "planet" and metas[0]["body"] == "earth"



def test_full_library_keeps_rotating():
    have = [dict(m["meta"], rendered="2026-12-01") for m in library.plan(library.MAX_CLIPS, index={"clips": []}, weights={})]
    assert len(have) == library.MAX_CLIPS
    bad = have[5]["key"]
    w = {"clips": {bad: {"n": 3, "mean": 0.4}}, "styles": {"toon": {"mean": 1.5}}}
    jobs = library.plan(2, index={"clips": have}, weights=w, today=date(2026, 12, 9))
    assert jobs and jobs[0]["meta"]["replaces"] == bad
    assert jobs[0]["meta"]["scene"] == have[5]["scene"] and jobs[0]["key"] not in {c["key"] for c in have}


def _tiny_clip(path: Path, n=12, size=(108, 192)):
    ff = overlay.ffmpeg()
    overlay._run([ff, "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size[0]}x{size[1]}:rate=30",
                    "-frames:v", str(n), "-pix_fmt", "yuv420p", str(path)], check=True)


def test_compose_remaps_and_titles(tmp_path):
    raw = tmp_path / "raw.mp4"
    _tiny_clip(raw)
    out = tmp_path / "out.mp4"
    track = [[0.5, 0.6, 0.2]] * 12
    overlay.compose(raw, out, {"width": 108, "height": 192, "frames": 20, "title": "1,321 EARTHS", "sub": "fit inside",
                               "accent": "amber", "style": "realistic"}, track)
    frames = overlay.read_frames(out, (108, 192))
    assert len(frames) == 20


def test_remap_keeps_whole_move():
    fr = [np.full((2, 2, 3), i * 10, np.uint8) for i in range(10)]
    out = overlay.remap(fr, 19)
    assert len(out) == 19 and out[0][0, 0, 0] == 0 and out[-1][0, 0, 0] == 90


def test_learn(tmp_path, monkeypatch):
    fx = tmp_path / "fx.jsonl"
    rows, lines = [], []
    today = date(2026, 12, 20)
    for k in range(10):
        ref = f"a12{k:02d}-x"
        three = k < 5
        rows.append({"id": f"v{k}", "ref": ref, "published": (today - timedelta(days=5)).isoformat(),
                     "score": 2.0 if three else 1.0})
        lines.append(json.dumps({"id": ref, "kind": "short", "effects": ["charts"] + (["b3d_planet", "b3d:toon"] if three else [])}))
    fx.write_text("\n".join(lines))
    sys.path.insert(0, str(ROOT / "tools"))
    import experiments
    monkeypatch.setattr(experiments, "scored_shorts", lambda d: rows)
    monkeypatch.setattr(library, "FX", fx)
    monkeypatch.setattr(library, "WEIGHTS", tmp_path / "w.json")
    st = library.learn(today, dry=True)
    assert st["use_p"] == 0.8 and st["styles"]["toon"]["n"] == 5 and st["styles"]["toon"]["mean"] > 1.5


def test_count_up():
    assert overlay._count("1,321", 0.0) == "0" and overlay._count("1,321", 1.0) == "1,321"
    assert overlay._count("4.2", 0.5) == "2.1" and overlay._count("EARTHS", 0.3) == "EARTHS"


def test_falls_back_to_planet_while_library_fills(tmp_path, monkeypatch):
    _lib(tmp_path, monkeypatch, [clip("planet", "mars", style="toon")])
    got = blender3d.available("Mars has the tallest volcano in the solar system.")   # orbits scene not rendered yet
    assert got == {"scene": "planet", "body": "mars", "bodies": []}
