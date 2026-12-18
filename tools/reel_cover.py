"""Cover (thumbnail) for Instagram/Facebook Reels, so the profile grid never shows the first frame of the video.

  python tools/reel_cover.py <mp4> "<title>" [out.jpg]      build a cover locally (check it by eye)

Why (owner 10/11/2026, screenshot of the Reels grid): with no cover_url Instagram takes the first frame. Our clips
open on a transition (c1110-ess-clip-a: a flat grey frame) or on a dark frame with small text, so the grid showed a
grey square and near-black tiles.

The cover (since 21/11/2026, "clean thumbnails, full screen"): 1080x1920 JPEG, the frame of the clip with the most
detail, sharp and full screen, with only the title in amber low in the 3:4 grid crop (y 240-1680) over a soft
gradient. Before: blurred, darkened frame behind brand line + big key number + white title. Only our own fonts (OFL)
and frames of our own video: no outside assets.

Hosting: Instagram fetches cover_url itself, so the JPEG goes to cosmosinnumbers.github.io/media/covers/ (secret
PAGES_TOKEN, as carousel_build.py). Without PAGES_TOKEN, or if the upload fails, best_offset() gives a thumb_offset
(ms) on the most detailed frame instead: never the first frame.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"
W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM = 420, 1500  # central 1080x1080
BRAND = {"space": (11, 16, 38), "cyan": (79, 209, 197), "amber": (246, 173, 85), "star": (247, 250, 252),
         "dust": (138, 148, 166)}
PAGES = "https://api.github.com/repos/cosmosinnumbers/cosmosinnumbers.github.io/contents/media/covers"
PUBLIC = "https://cosmosinnumbers.github.io/media/covers"
RAW = "https://raw.githubusercontent.com/cosmosinnumbers/cosmosinnumbers.github.io/main/media/covers"
# a number with its unit: "8 minutes", "1.3 seconds", "45.22 km", "1,200 light-years", "499 s", "4.6 billion"
NUM = re.compile(r"(\d[\d,.]*\s*(?:%|(?:billion|million|trillion|thousand)\b)?\s*"
                 r"(?:light[- ]years?|light[- ]days?|years?|seconds?|minutes?|hours?|days?|km/s|km|miles?|times|"
                 r"degrees|°C|K|kg|tons?|s)?\b)", re.I)


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def duration(mp4: str) -> float:
    r = subprocess.run([ffmpeg(), "-i", str(mp4)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def frame(mp4: str, t: float, out: Path) -> Path | None:
    subprocess.run([ffmpeg(), "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920", str(out)],
                   capture_output=True)
    return out if out.exists() and out.stat().st_size else None


def has_text(g) -> bool:
    """Big text over the picture (an Impact Frame number, a Vertigo line, a headline): rows where sharp letter
    strokes run across more than 40% of the width in a band 4-60 px high (frame at 270x480, captions zone cut)."""
    import numpy as np
    e = np.zeros(g.shape, bool)
    e[:, 1:] = np.abs(np.diff(g.astype(np.int16), axis=1)) > 70
    d = e.copy()
    for k in range(1, 6):
        d[:, k:] |= e[:, :-k]
        d[:, :-k] |= e[:, k:]
    good = []
    for y in range(g.shape[0]):
        r = np.r_[0, d[y].astype(np.int8), 0]
        st, en = np.flatnonzero(np.diff(r) == 1), np.flatnonzero(np.diff(r) == -1)
        if len(st):
            k = int(np.argmax(en - st))
            if en[k] - st[k] >= 0.35 * g.shape[1] and e[y, st[k]:en[k]].mean() > 0.07:
                good.append(y)
    band = 0
    for i, y in enumerate(good):
        band = band + 1 if i and y - good[i - 1] <= 2 else 1
        if (i + 1 == len(good) or good[i + 1] - y > 2) and 4 <= band <= 60:
            return True
    return False


def has_lines(g) -> bool:
    """Straight edges across the frame: the white borders of a collage of photos, the axes of a chart, the frame of
    a card. Photos of space have none (18/12/2026, owner, Shorts tab screenshot: covers with a grid of screenshots,
    a chart, a collage of three photos)."""
    import numpy as np
    h, w = g.shape
    gi = g.astype(np.int16)
    dy = np.abs(np.diff(gi, axis=0)) > 45          # horizontal edges
    dx = np.abs(np.diff(gi, axis=1)) > 45          # vertical edges
    my, mx = int(h * 0.04), int(w * 0.04)
    rows = dy[my:h - my - 1, mx:w - mx].mean(1)
    cols = dx[my:h - my, mx:w - mx - 1].mean(0)
    return bool(rows.max(initial=0) > 0.55 or cols.max(initial=0) > 0.55)


def detail(path: Path, boxed_crop: bool = False) -> float:
    """How good a frame is as a cover: one sharp, colourful subject. Never the cover (-1): our navy
    motion-graphics cards (charts, phone, typewriter), frames with big text on them (Impact Frame numbers,
    kinetic lines: covers with two titles, 02/12/2026), collages, charts and panels (straight lines, 18/12/2026),
    flat grey or near-black frames."""
    from PIL import Image, ImageFilter, ImageStat
    import numpy as np
    im = Image.open(path).convert("RGB").resize((270, 480))
    a = np.asarray(im).astype(np.int16)
    if not boxed_crop and (np.abs(a - np.array(BRAND["space"], np.int16)).sum(-1) < 40).mean() > 0.3:
        return -1.0
    if boxed_crop and navy(a).mean() > 0.3:        # a chart or a card inside the box
        return -1.0
    g = np.asarray(im.convert("L"))
    if has_text(g[:310]):   # above the burnt-in captions (y < ~1240 of 1920)
        return -1.0
    if has_lines(g[:330]):
        return -1.0
    if (g > 165).mean() > 0.3:                    # a paper card ("WHAT GOES FIRST?"), a white slide
        return -1.0
    st = ImageStat.Stat(im.convert("L"))
    if st.mean[0] < 18 or st.stddev[0] < 14:
        return -1.0
    r, gg, b = a[..., 0], a[..., 1], a[..., 2]
    rg, yb = r - gg, (r + gg) / 2 - b
    colour = float(np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean()))   # Hasler-Suesstrunk
    edges = np.asarray(im.convert("L").filter(ImageFilter.FIND_EDGES)).astype(np.float32)
    centre = edges[100:330, 45:225].mean()        # the subject sits in the middle of our Shorts
    return st.stddev[0] + 0.25 * st.mean[0] + 0.6 * colour + 0.8 * centre


def best_frame(mp4: str, tmp: Path, n: int = 16) -> tuple[Path | None, float]:
    """The best clean frame of the clip, after the opening headline: earlier frames count a little more (the
    subject comes first; 02/12/2026: frames at 60% of the Pleiades clip were Jupiter and a rocket, off topic).
    None if every frame is a card, a chart or text: the cover is then type on the brand navy."""
    d = duration(mp4) or 10.0
    a, b = max(2.6, d * 0.06), max(3.0, d * 0.6)
    best, best_t, score = None, min(a, d * 0.5), -1.0     # no good frame: an offset after the opening
    for i in range(n):
        t = a + (b - a) * i / max(n - 1, 1)
        f = frame(mp4, t, tmp / f"f{i}.png")
        if not f:
            continue
        if (s := detail(f)) > 0 and (s := s * (1 - 0.35 * i / max(n - 1, 1))) > score:
            best, best_t, score = f, t, s
    if best is None:      # older "box" clips: a 16:9 picture on a navy page. Its centre, enlarged, is the cover
        for i in range(n):
            f = tmp / f"f{i}.png"
            if f.exists() and (c := boxed(f)) and (sc := detail(c, True)) > score:
                best, best_t, score = c, a + (b - a) * i / max(n - 1, 1), sc
    return best, best_t


def navy(a) -> "np.ndarray":
    """Pixels of the brand's navy pages and cards: dark and clearly blue (a black sky in a photo is neutral)."""
    a = a.astype(np.int16) if hasattr(a, "astype") else a
    return (a[..., 2] - a[..., 0] > 12) & (a.mean(-1) < 90)


def boxed(path: Path) -> Path | None:
    """The picture inside a 16:9 box on the navy page of the older clips, cropped to its central 9:16 and
    enlarged, or None. The box: the longest run of rows that are not navy, about 9/16 of the width high."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    pic = navy(a)[:, int(W * 0.1):int(W * 0.9)].mean(1) < 0.25
    best, run, start = (0, 0), 0, 0
    for y in range(int(H * 0.1), int(H * 0.8)):
        if pic[y]:
            start = y if not run else start
            run += 1
            if run > best[1] - best[0]:
                best = (start, y)
        else:
            run = 0
    top, bot = best
    if not 0.8 * W * 9 / 16 < bot - top < 1.2 * W * 9 / 16:
        return None
    top, bot = top + 6, bot - 6
    w = int((bot - top) * 9 / 16)
    out = path.with_name(path.stem + "-box.png")
    im.crop(((W - w) // 2, top, (W + w) // 2, bot)).resize((W, H), Image.LANCZOS).save(out)
    return out


def best_offset(mp4: str) -> int:
    """thumb_offset in ms for the most detailed frame (fallback when the cover cannot be hosted)."""
    with tempfile.TemporaryDirectory() as d:
        return int(best_frame(mp4, Path(d))[1] * 1000)


def font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / name), size)


def wrap(draw, text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=f) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def fit(draw, text: str, name: str, start: int, width: int, max_lines: int, floor: int = 56):
    size = start
    while size > floor:
        f = font(name, size)
        lines = wrap(draw, text, f, width)
        if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= width for l in lines):
            return f, lines
        size -= 6
    f = font(name, floor)
    return f, wrap(draw, text, f, width)[:max_lines]


def clean_title(title: str) -> str:
    t = re.sub(r"#\w+", "", title.split("\n")[0]).strip()
    return re.sub(r"\s+", " ", t) or "Cosmos in Numbers"


def key_number(title: str) -> str | None:
    sys.path.insert(0, str(ROOT / "video" / "ytf"))
    from director import catalog_name   # "Barnard 68", "Voyager 1": names, not the number of the story
    m = next((m for m in NUM.finditer(title) if not catalog_name(title, m.start())), None)
    if not m:
        return None
    n = m[1].strip(" ,.")
    return n if re.search(r"\d", n) and len(n) <= 18 else None


def trim(title: str) -> str:
    """The title without the channel's boilerplate: "Rewind:", "(NASA data)", hashtags."""
    t = re.sub(r"\((?:NASA|ESA|ESO)[^)]*\)|^\s*(?:Rewind|Update|New|Breaking)\s*:\s*", "", clean_title(title), flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -:")


def hook(title: str) -> tuple[str, str, str]:
    """The cover text, split around the key number: (before, number, after), upper case. A thumbnail reads in half
    a second, so the channel's boilerplate goes: "Rewind:", "(NASA data)", hashtags. No number: ("", "", title)."""
    t = trim(title)
    k = key_number(t)
    if k and (i := t.find(k)) >= 0:
        return t[:i].strip(" ,:-").upper(), k.upper(), t[i + len(k):].strip(" ,:-?").upper()
    return "", "", t.upper()


def keyword(title: str) -> str:
    """The word of a hook without a number that goes amber: a name (capitalised, not the first word: GEMINIDS,
    SUN, VOYAGER), else the longest word."""
    _, _, t = hook(title)
    orig = trim(title).split()
    words = [w.strip(",.:;?!") for w in t.split()]
    names = [w.strip(",.:;?!").upper() for w in orig[1:] if w[:1].isupper() and len(w.strip(",.:;?!")) > 2]
    names = [w for w in names if w in words]
    return names[0] if names else max(words, key=len, default="")


def shadow_text(im, xy, text, f, fill, blur=14, alpha=200):
    """Text with a soft dark glow behind it (readable on any photo, cleaner than a black outline)."""
    from PIL import Image, ImageDraw, ImageFilter
    lay = Image.new("L", im.size, 0)
    ImageDraw.Draw(lay).text(xy, text, font=f, fill=alpha, anchor="lt", stroke_width=4)
    im.paste((0, 0, 0), (0, 0), lay.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(im).text(xy, text, font=f, fill=fill, anchor="lt")


def build(mp4: str, title: str, out: str | Path) -> Path:
    """Cover of a Short / Reel (owner 21/11/2026: clean, full screen; 18/12/2026: the YouTube Shorts tab showed
    frames picked by YouTube, half captions, collages, charts: "troppo brutte").
    The best photo-like frame of the clip on the whole 9:16 (no cards, charts, collages, text), the burned-in
    captions blurred away, a soft navy fade at the bottom and one short hook: the key number huge in amber with
    the words around it in white (Space Grotesk Bold, as the YouTube thumbnails), all inside y 1000-1640, which
    is in the 3:4 Instagram grid crop (240-1680) and above the view count of the YouTube Shorts tab."""
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    out = Path(out)
    with tempfile.TemporaryDirectory() as d:
        bg_path, _ = best_frame(mp4, Path(d))
        im = Image.open(bg_path).convert("RGB").resize((W, H)) if bg_path else Image.new("RGB", (W, H), BRAND["space"])
    y = np.arange(H, dtype=np.float32)[:, None]
    row = np.zeros((1, W), np.float32)
    # captions (y ~1150-1500 in our Shorts) become a smudge under the hook; the top keeps the photo sharp
    blur_a = (np.clip((y - 980) / 200, 0, 1) * 255 + row).astype(np.uint8)
    im = Image.composite(im.filter(ImageFilter.GaussianBlur(30)), im, Image.fromarray(blur_a, "L"))
    shade_a = (np.clip((y - 820) / 760, 0, 1) ** 1.1 * 215 + np.clip(1 - y / 220, 0, 1) ** 2 * 70 + row)
    im = Image.composite(Image.new("RGB", (W, H), BRAND["space"]), im, Image.fromarray(shade_a.astype(np.uint8), "L"))
    dr = ImageDraw.Draw(im)
    m = 84
    before, num, after = hook(title)
    blocks = []      # (text lines, font, colour, gap after)
    if num:
        if before:
            f, ls = fit(dr, before, "SpaceGrotesk-Bold.ttf", 70, W - 2 * m, 2, floor=50)
            blocks.append((ls, f, BRAND["star"], 18))
        f, ls = fit(dr, num, "SpaceGrotesk-Bold.ttf", 300, W - 2 * m, 2 if " " in num else 1, floor=110)
        blocks.append((ls, f, BRAND["amber"], 14))
        if after:
            f, ls = fit(dr, after, "SpaceGrotesk-Bold.ttf", 84, W - 2 * m, 2, floor=56)
            blocks.append((ls, f, BRAND["star"], 0))
    else:
        f, ls = fit(dr, after, "SpaceGrotesk-Bold.ttf", 128, W - 2 * m, 4, floor=70)
        blocks.append((ls, f, None, 0))      # None: white, the key word in amber
    hot = keyword(title)
    lh = lambda f: int(f.size * 1.04)
    total = sum(lh(f) * len(ls) + gap for ls, f, _, gap in blocks)
    yy = max(1000, 1640 - total)
    for ls, f, col, gap in blocks:
        for line in ls:
            x = (W - dr.textlength(line, font=f)) / 2
            top = f.getbbox(line, anchor="lt")[1]
            if col:
                shadow_text(im, (x, yy - top), line, f, col)
            else:
                for w in line.split():
                    shadow_text(im, (x, yy - top), w, f, BRAND["amber"] if w.strip(",.:;?!") == hot else BRAND["star"])
                    x += dr.textlength(w + " ", font=f)
            yy += lh(f)
        yy += gap
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90, optimize=True)
    return out


def host(path: Path, name: str) -> str | None:
    """Upload to cosmosinnumbers.github.io/media/covers/<name> and return a URL that answers 200, else None."""
    tok = (os.environ.get("PAGES_TOKEN") or "").strip()
    if not tok:
        print("cover: no PAGES_TOKEN, using thumb_offset")
        return None
    head = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    api = f"{PAGES}/{name}"
    try:
        old = requests.get(api, headers=head, timeout=60)
        body = {"message": f"media: copertina Reel {name}", "content": base64.b64encode(path.read_bytes()).decode()}
        if old.status_code == 200:
            body["sha"] = old.json()["sha"]
        r = requests.put(api, headers=head, timeout=120, json=body)
        if r.status_code not in (200, 201):
            print(f"cover: github.io upload HTTP {r.status_code}, using thumb_offset")
            return None
        for url, wait in ((f"{PUBLIC}/{name}", 180), (f"{RAW}/{name}", 30)):  # Pages deploys in ~1 min
            end = time.time() + wait
            while time.time() < end:
                if requests.head(url, timeout=30, allow_redirects=True).status_code == 200:
                    return url
                time.sleep(10)
    except requests.RequestException as e:
        print(f"cover: hosting failed ({type(e).__name__}), using thumb_offset")
        return None
    print("cover: not reachable yet, using thumb_offset")
    return None


def for_reel(mp4: str, title: str) -> dict:
    """Extra params for the IG REELS container: {"cover_url": ...} or {"thumb_offset": ms}. Never raises."""
    try:
        name = re.sub(r"[^a-z0-9-]+", "-", Path(mp4).stem.lower()).strip("-")[:60] or "reel"
        cover = build(mp4, title, Path(tempfile.gettempdir()) / f"{name}.jpg")
        url = host(cover, f"{name}.jpg")
        if url:
            print("cover:", url)
            return {"cover_url": url}
    except Exception as e:  # noqa: BLE001  (a cover must never block the Reel)
        print(f"cover: build failed ({type(e).__name__}: {str(e)[:120]}), using thumb_offset")
    try:
        return {"thumb_offset": str(best_offset(mp4))}
    except Exception:  # noqa: BLE001
        return {"thumb_offset": "2000"}


def local_cover(mp4: str, title: str) -> Path | None:
    """The cover JPEG on disk (Facebook takes it as the `thumb` file), or None."""
    try:
        name = re.sub(r"[^a-z0-9-]+", "-", Path(mp4).stem.lower()).strip("-")[:60] or "reel"
        return build(mp4, title, Path(tempfile.gettempdir()) / f"{name}-fb.jpg")
    except Exception as e:  # noqa: BLE001
        print(f"cover: build failed ({type(e).__name__}), Facebook picks its own")
        return None


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    print(build(a[0], a[1], a[2] if len(a) > 2 else Path(a[0]).with_suffix(".cover.jpg")))
    print(json.dumps({"key_number": key_number(clean_title(a[1]))}))
