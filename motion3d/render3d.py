"""Render 3D library clips with Blender: python motion3d/render3d.py <jobs.json>

jobs.json: [{"effect": "b3d_planet", "out": "/abs/raw.mp4", "props": {width, height, fps, frames, style, camera,
body, bodies, seed, quality}}]. One JSON line per job ({"ok": out, "effect", "s"} or {"fail": out, "error"}), exit 0
even if jobs fail. The clips have no text: titles are added per video by overlay.compose (crisp, and the same clip
serves many videos). Needs `pip install bpy` (Blender 5.x as a Python module, Python 3.13).

Per job: build the scene (scenes3d.BUILDERS), render the frames with Cycles on CPU at the quality's scale,
grade each frame (overlay.grade: bloom, vignette, grain) at the final size, encode H.264.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

import overlay  # noqa: E402


def subject_track(s) -> list:
    """Screen position of the scene's subject on every frame: [[x, y, r]] with x, y in 0..1 from the top-left and r
    its apparent radius as a fraction of the frame width. The 2D callouts of overlay.compose follow it."""
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    name = s.get("track_obj")
    o = bpy.data.objects.get(name) if name else None
    if o is None or s.camera is None:
        return []
    r = float(s.get("track_r", 1.0))
    out = []
    for f in range(s.frame_start, s.frame_end + 1):
        s.frame_set(f)
        c = o.matrix_world.translation
        right = s.camera.matrix_world.to_3x3().col[0].normalized()
        k = max(o.matrix_world.to_scale())
        a = world_to_camera_view(s, s.camera, c)
        b = world_to_camera_view(s, s.camera, c + right * r * k)
        out.append([round(a.x, 4), round(1 - a.y, 4), round(abs(b.x - a.x), 4) if a.z > 0 else 0.0])
    s.frame_set(s.frame_start)
    return out


def run(job: dict) -> float:
    import bpy
    import lib3d
    import scenes3d
    t0 = time.time()
    p = job["props"]
    s = lib3d.setup(job)
    scenes3d.BUILDERS[job["effect"].removeprefix("b3d_")](p)
    size = (int(p.get("width", 1080)), int(p.get("height", 1920)))
    track = subject_track(s)
    if track:
        Path(job["out"]).with_suffix(".json").write_text(json.dumps({"track": track}), "utf-8")
    tmp = Path(tempfile.mkdtemp(prefix="b3d_"))
    try:
        s.render.filepath = str(tmp / "f_")
        bpy.ops.render.render(animation=True)
        frames = sorted(tmp.glob("f_*.png"))
        if not frames:
            raise RuntimeError("no frames rendered")
        for k, fp in enumerate(frames):
            overlay.grade(Image.open(fp), size, p.get("style", "realistic"), k).save(tmp / f"p_{k:04d}.png",
                                                                                 compress_level=1)
        Path(job["out"]).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([overlay.ffmpeg(), "-y", "-loglevel", "error", "-framerate", str(p.get("fps", 30)), "-i",
                        str(tmp / "p_%04d.png"), "-c:v", "libx264", "-crf", "15", "-preset", "slow", "-pix_fmt",
                        "yuv420p", job["out"]], check=True, timeout=900)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return time.time() - t0


def main():
    jobs = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    for job in jobs:
        try:
            secs = run(job)
            print(json.dumps({"ok": job["out"], "effect": job["effect"], "s": round(secs, 1)}), flush=True)
        except Exception as e:  # noqa: BLE001 - one failed scene never stops the others
            print(json.dumps({"fail": job["out"], "effect": job["effect"], "error": f"{type(e).__name__}: {e}"[:400]}),
                  flush=True)


if __name__ == "__main__":
    main()
