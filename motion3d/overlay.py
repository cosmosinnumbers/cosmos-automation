"""Finishing of a 3D clip, without Blender (plain PIL + numpy + ffmpeg): runs inside the video pipeline.

  grade(frame, style, k)          bloom (realistic / neon), vignette, moving film grain: baked into library clips
  compose(raw, out, props)        a library clip -> the scene of one video: time-remapped to props.frames (the whole
                                  camera move always plays, 0.6x-2.2x speed, blended between frames), the title and
                                  sub of the sentence drawn at full resolution, the "3D ANIMATION" label (brand rule:
                                  an illustration is never passed off as a photo), H.264.
Titles enter from 0.94 scale with a small rise (bezier 0.16, 1, 0.3, 1 over 14 frames) and then hold still while read.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
TITLE_FONT = ROOT / "assets" / "fonts" / "Inter-Bold.ttf"
LABEL_FONT = ROOT / "assets" / "fonts" / "Inter-SemiBold.ttf"
COL = {"star": (247, 250, 252), "amber": (246, 173, 85), "dust": (170, 180, 198), "ink": (8, 10, 24)}
LABEL = "3D ANIMATION"


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"


def grade(img: Image.Image, size: tuple[int, int], style: str, k: int) -> Image.Image:
    img = img.convert("RGB")
    if img.size != size:
        img = img.resize(size, Image.LANCZOS)
    a = np.asarray(img).astype(np.float32)
    if style in ("realistic", "neon"):   # bloom: bright pass, blur at quarter size, screen-added
        bright = np.clip(a - 170, 0, None) * (255 / 85)
        small = Image.fromarray(bright.astype(np.uint8)).resize((size[0] // 4, size[1] // 4), Image.BILINEAR)
        glow = np.asarray(small.filter(ImageFilter.GaussianBlur(size[0] / 360)).resize(size, Image.BILINEAR)).astype(np.float32)
        a = 255 - (255 - a) * (255 - glow * (0.55 if style == "realistic" else 0.9)) / 255
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    a *= (1 - 0.28 * np.clip(r - 0.55, 0, 1) ** 1.6)[..., None]
    if style != "toon":   # moving film grain, light (flat cartoon colours stay clean)
        a += np.random.default_rng(k).normal(0, 255 * 0.035, (h, w, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _enter(k: int, at: int, n: int = 14) -> float:
    p = min(1.0, max(0.0, (k - at) / n))
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        x = 3 * 0.16 * m * (1 - m) ** 2 + 3 * 0.3 * m * m * (1 - m) + m ** 3
        lo, hi = (m, hi) if x < p else (lo, m)
    t = (lo + hi) / 2
    return 3 * t * (1 - t) ** 2 + 3 * t * t * (1 - t) + t ** 3


def _fit(text: str, size: int, max_w: int) -> ImageFont.FreeTypeFont:
    while True:
        f = ImageFont.truetype(str(TITLE_FONT), size)
        if f.getbbox(text)[2] <= max_w or size <= 18:
            return f
        size = int(size * 0.92)


def text_layers(size: tuple[int, int], props: dict) -> list:
    """Title + sub as ready RGBA images: [(img, centre_y, enter_frame)]."""
    w, h = size
    style = props.get("style", "realistic")
    portrait = h > w
    ty = 0.19 if portrait else 0.16
    lines = [(props.get("title", ""), ty, 0.062 if portrait else 0.09,
              "amber" if props.get("accent") == "amber" else "star", 3),
             (props.get("sub", ""), ty + (0.055 if portrait else 0.085), 0.026 if portrait else 0.04,
              "dust" if style != "toon" else "star", 7)]
    out = []
    for text, rel_y, rel_size, color, at in lines:
        if not text:
            continue
        f = _fit(text, round(h * rel_size), round(w * 0.86))
        b = f.getbbox(text)
        tw, th = b[2] - b[0], b[3] - b[1]
        pad = round(th * 0.8)
        img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        stroke = max(2, round(th * (0.12 if style == "toon" else 0.05)))
        d.text((pad - b[0], pad - b[1]), text, font=f, fill=COL[color] + (255,), stroke_width=stroke,
               stroke_fill=COL["ink"] + (255 if style == "toon" else 150,))
        if style in ("realistic", "neon"):   # soft glow behind the letters
            glow = img.split()[3].filter(ImageFilter.GaussianBlur(th * 0.25))
            g = Image.new("RGBA", img.size, COL[color] + (0,))
            g.putalpha(glow.point(lambda v: int(v * 0.55)))
            img = Image.alpha_composite(g, img)
        out.append((img, round(h * rel_y), at))
    return out


def finish(frame: Image.Image, k: int, texts: list, label: str = LABEL) -> Image.Image:
    out = frame.convert("RGBA")
    w, h = out.size
    for timg, cy, at in texts:
        q = _enter(k, at)
        if q <= 0:
            continue
        s = 0.94 + 0.06 * q
        t = timg.resize((max(1, round(timg.width * s)), max(1, round(timg.height * s))), Image.BILINEAR)
        t.putalpha(t.split()[3].point(lambda v: int(v * min(1.0, q * 1.4))))
        out.alpha_composite(t, ((w - t.width) // 2, cy + round(h * 0.02 * (1 - q)) - t.height // 2))
    out = out.convert("RGB")
    if label:
        d = ImageDraw.Draw(out)
        fs = max(14, round(w * 0.022))
        try:
            f = ImageFont.truetype(str(LABEL_FONT), fs)
        except OSError:
            f = ImageFont.load_default()
        d.text((round(w * 0.05), round(h * 0.95 - fs)), label, font=f, fill=(235, 240, 248),
               stroke_width=max(1, fs // 10), stroke_fill=(0, 0, 0))
    return out


def read_frames(path: Path, size: tuple[int, int]) -> list[np.ndarray]:
    w, h = size
    r = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(path), "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=300, check=True)
    n = len(r.stdout) // (w * h * 3)
    return [np.frombuffer(r.stdout, np.uint8, w * h * 3, i * w * h * 3).reshape(h, w, 3) for i in range(n)]


def remap(frames: list[np.ndarray], n: int) -> list[np.ndarray]:
    """n frames covering the whole clip: speeds the move up or slows it down, blending neighbours."""
    m = len(frames)
    if m == n or m < 2:
        return frames[:n] if m >= n else frames + frames[-1:] * (n - m)
    out = []
    for i in range(n):
        x = i * (m - 1) / max(1, n - 1)
        a, f = int(x), x - int(x)
        if f < 0.08 or a + 1 >= m:
            out.append(frames[a])
        elif f > 0.92:
            out.append(frames[a + 1])
        else:
            out.append((frames[a] * (1 - f) + frames[a + 1] * f).astype(np.uint8))
    return out


def compose(raw: Path, out: Path, props: dict) -> None:
    size = (int(props.get("width", 1080)), int(props.get("height", 1920)))
    frames = remap(read_frames(raw, size), int(props.get("frames", 90)))
    texts = text_layers(size, props)
    p = subprocess.Popen([ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                          f"{size[0]}x{size[1]}", "-r", str(props.get("fps", 30)), "-i", "-", "-c:v", "libx264", "-crf",
                          "16", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    try:
        for k, fr in enumerate(frames):
            p.stdin.write(np.asarray(finish(Image.fromarray(fr), k, texts, props.get("label", LABEL))).tobytes())
    finally:
        p.stdin.close()
        p.wait(timeout=300)
    if p.returncode:
        raise RuntimeError(f"ffmpeg exit {p.returncode}")
