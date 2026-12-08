"""Finishing of a 3D clip, without Blender (plain PIL + numpy + ffmpeg): runs inside the video pipeline.

  grade(frame, style, k)          bloom (realistic / neon), vignette, moving film grain: baked into library clips
  compose(raw, out, props)        a library clip -> the scene of one video: time-remapped to props.frames (the whole
                                  camera move always plays, 0.6x-2.2x speed, blended between frames), the title and
                                  sub of the sentence drawn at full resolution, the "3D ANIMATION" label (brand rule:
                                  an illustration is never passed off as a photo), H.264.
Titles enter from 0.94 scale with a small rise (bezier 0.16, 1, 0.3, 1 over 14 frames) and then hold still while read.
"""
from __future__ import annotations

import re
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
_run = subprocess.run   # bound at import: a test that swaps subprocess.run elsewhere does not reach the decoder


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
    # film grain is added per video in finish(): baked in, it made library clips 60+ MB (noise does not compress)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def grain(img: Image.Image, k: int, style: str) -> Image.Image:
    """Moving film grain, light (flat cartoon colours stay clean)."""
    if style == "toon":
        return img
    a = np.asarray(img).astype(np.int16)
    n = np.random.default_rng(k).normal(0, 255 * 0.035, (a.shape[0], a.shape[1], 1)).astype(np.int16)
    return Image.fromarray(np.clip(a + n, 0, 255).astype(np.uint8))


def _curve(p: float, c=(0.16, 1, 0.3, 1)) -> float:
    p = min(1.0, max(0.0, p))
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        x = 3 * c[0] * m * (1 - m) ** 2 + 3 * c[2] * m * m * (1 - m) + m ** 3
        lo, hi = (m, hi) if x < p else (lo, m)
    t = (lo + hi) / 2
    return 3 * c[1] * t * (1 - t) ** 2 + 3 * c[3] * t * t * (1 - t) + t ** 3


ENTER, EXIT, LAND = (0.16, 1, 0.3, 1), (0.6, 0, 0.9, 0.35), (0.55, 0, 0.2, 1.12)


def _enter(k: int, at: int, n: int = 14) -> float:
    return _curve((k - at) / n, ENTER) if k >= at else 0.0


def _fit(text: str, size: int, max_w: int) -> ImageFont.FreeTypeFont:
    while True:
        f = ImageFont.truetype(str(TITLE_FONT), size)
        if f.getbbox(text)[2] <= max_w or size <= 18:
            return f
        size = int(size * 0.92)


NUM = re.compile(r"^(\d[\d,]*(?:\.\d+)?)(.*)$")


def _count(word: str, q: float) -> str:
    """The number of a word counted up to its value (q 0->1, the landing curve may overshoot: clamp)."""
    m = NUM.match(word)
    if not m:
        return word
    tok, rest = m.group(1), m.group(2)
    v = float(tok.replace(",", ""))
    dec = len(tok.split(".")[1]) if "." in tok else 0
    x = v * min(1.0, max(0.0, q))
    txt = f"{x:,.{dec}f}" if "," in tok else f"{x:.{dec}f}"
    return txt + rest


def _word_img(text, f, color, style):
    b = f.getbbox(text)
    tw, th = b[2] - b[0], max(1, b[3] - b[1])
    pad = round(f.size * 0.45)
    img = Image.new("RGBA", (tw + 2 * pad, f.size + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    stroke = max(2, round(f.size * (0.09 if style == "toon" else 0.035)))
    d.text((pad - b[0], pad), text, font=f, fill=COL[color] + (255,), stroke_width=stroke,
           stroke_fill=COL["ink"] + (255 if style == "toon" else 150,))
    if style in ("realistic", "neon"):   # soft glow behind the letters
        glow = img.split()[3].filter(ImageFilter.GaussianBlur(f.size * 0.18))
        g = Image.new("RGBA", img.size, COL[color] + (0,))
        g.putalpha(glow.point(lambda v: int(v * 0.55)))
        img = Image.alpha_composite(g, img)
    return img


class Titles:
    """Kinetic title: the words land one after the other (3 frames apart, 0.94 -> 1 with a small rise), a leading
    number counts up to its value with the landing curve (the one hero moment of the scene), the accent colour goes
    on the number only; the sub line follows 4 frames after the last word. Everything holds still while it is read
    and leaves fast in the last frames (exit curve, 60% of the entry time)."""

    def __init__(self, size, props):
        self.w, self.h = size
        self.style = props.get("style", "realistic")
        portrait = self.h > self.w
        self.ty = round(self.h * (0.19 if portrait else 0.16))
        self.sy = round(self.h * ((0.19 + 0.055) if portrait else (0.16 + 0.085)))
        title = props.get("title", "")
        self.words = title.split()
        self.f = _fit(title, round(self.h * (0.062 if portrait else 0.09)), round(self.w * 0.86)) if title else None
        self.sub = props.get("sub", "")
        self.fs = _fit(self.sub, round(self.h * (0.026 if portrait else 0.04)), round(self.w * 0.8)) if self.sub else None
        self.accent = props.get("accent") == "amber"
        self.total = int(props.get("frames", 90))
        self.count = bool(self.words) and bool(NUM.match(self.words[0])) and self.accent
        self.cache = {}
        if self.f:
            space = self.f.getlength(" ")
            widths = [self.f.getlength(wd) for wd in self.words]
            x = (self.w - (sum(widths) + space * (len(widths) - 1))) / 2
            self.xs = []
            for wd in widths:
                self.xs.append(x + wd / 2)
                x += wd + space
        self.sub_at = 3 + 3 * len(self.words) + 4

    def color(self, k):
        return "amber" if self.accent and k == 0 else "star"

    def img(self, k, text):
        key = (k, text)
        if key not in self.cache:
            self.cache[key] = _word_img(text, self.f, self.color(k), self.style)
        return self.cache[key]

    def draw(self, out: Image.Image, fr: int):
        leave = _curve((fr - (self.total - 8)) / 8, EXIT) if fr >= self.total - 8 else 0.0
        if self.f:
            for k, wd in enumerate(self.words):
                at = 3 + 3 * k
                q = _enter(fr, at)
                if q <= 0:
                    continue
                text = _count(wd, _curve((fr - at) / 20, LAND)) if (k == 0 and self.count) else wd
                self._paste(out, self.img(k, text), self.xs[k], self.ty, q, leave)
        if self.fs:
            q = _enter(fr, self.sub_at)
            if q > 0:
                if ("sub", self.sub) not in self.cache:
                    self.cache[("sub", self.sub)] = _word_img(self.sub, self.fs, "dust" if self.style != "toon" else "star",
                                                              self.style)
                self._paste(out, self.cache[("sub", self.sub)], self.w / 2, self.sy, q, leave)

    def _paste(self, out, img, cx, cy, q, leave):
        s = 0.94 + 0.06 * q
        t = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BILINEAR)
        a = min(1.0, q * 1.4) * (1 - leave)
        if a <= 0.01:
            return
        t.putalpha(t.split()[3].point(lambda v: int(v * a)))
        dy = round(self.h * (0.02 * (1 - q) - 0.015 * leave))
        out.alpha_composite(t, (round(cx - t.width / 2), round(cy + dy - t.height / 2)))


def callout(out: Image.Image, fr: int, track: list, start: int, total: int, style: str, label_y: int):
    """A ring that follows the subject on screen (tracked from Blender), drawn on clockwise, then a thin leader line
    from the ring up towards the title: the callout of an explainer, locked to the 3D object."""
    if not track or fr >= len(track):
        return
    w, h = out.size
    x, y, r = track[fr]
    if r <= 0 or not (0.08 < x < 0.92 and 0.25 < y < 0.95) or not 0.03 < r < 0.36:
        return
    leave = _curve((fr - (total - 8)) / 8, EXIT) if fr >= total - 8 else 0.0
    q = _enter(fr, start, 16)
    if q <= 0 or leave >= 1:
        return
    col = COL["amber"] if style != "neon" else (79, 209, 197)
    a = int(255 * (1 - leave) * 0.9)
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy, rr = x * w, y * h, r * w * 1.14
    lw = max(2, round(w * 0.0032))
    d.arc((cx - rr, cy - rr, cx + rr, cy + rr), -90, -90 + 360 * q, fill=col + (a,), width=lw)
    ql = _enter(fr, start + 10, 12)
    if ql > 0:   # leader: from the top of the ring towards the title, drawn on upwards
        y0, y1 = cy - rr, label_y + h * 0.03
        if y0 - y1 > h * 0.04:
            d.line((cx, y0, cx, y0 - (y0 - y1) * ql), fill=col + (a,), width=lw)
            d.ellipse((cx - lw * 2, y0 - lw * 2, cx + lw * 2, y0 + lw * 2), fill=col + (a,))
    out.alpha_composite(layer)


def finish(frame: Image.Image, k: int, titles: "Titles | None", label: str = LABEL, track=None,
           style: str = "realistic") -> Image.Image:
    out = frame.convert("RGBA")
    w, h = out.size
    if track and titles is not None:
        callout(out, k, track, titles.sub_at + 2, titles.total, style, titles.sy)
    if titles is not None:
        titles.draw(out, k)
    out = grain(out.convert("RGB"), k, style)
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
    r = _run([ffmpeg(), "-nostdin", "-loglevel", "error", "-i", str(path), "-vf", f"scale={w}:{h}", "-f", "rawvideo",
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


def remap_track(track: list, n: int) -> list:
    m = len(track)
    if not m:
        return []
    return [track[min(m - 1, round(i * (m - 1) / max(1, n - 1)))] for i in range(n)]


def compose(raw: Path, out: Path, props: dict, track: list | None = None) -> None:
    size = (int(props.get("width", 1080)), int(props.get("height", 1920)))
    n = int(props.get("frames", 90))
    frames = remap(read_frames(raw, size), n)
    titles = Titles(size, {**props, "frames": n}) if (props.get("title") or props.get("sub")) else None
    trk = remap_track(track or [], n)
    p = subprocess.Popen([ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                          f"{size[0]}x{size[1]}", "-r", str(props.get("fps", 30)), "-i", "-", "-c:v", "libx264", "-crf",
                          "16", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL)
    try:
        for k, fr in enumerate(frames):
            img = finish(Image.fromarray(fr), k, titles, props.get("label", LABEL), trk, props.get("style", "realistic"))
            p.stdin.write(np.asarray(img).tobytes())
    finally:
        p.stdin.close()
        p.wait(timeout=300)
    if p.returncode:
        raise RuntimeError(f"ffmpeg exit {p.returncode}")
