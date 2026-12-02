"""Owner 02/12/2026: every effect in rotation, covers in one style, Hindi and Arabic captions."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "video" / "ytf"))
sys.path.insert(0, str(ROOT / "tools"))
import director  # noqa: E402


def timings(sentences):
    t, out = 0.0, []
    for s in sentences:
        d = len(s.split()) * 0.33
        out.append({"start": t, "end": t + d, "text": s})
        t += d + 0.15
    return {"duration": t, "segments": [{"sentences": out}]}


TXT = ["Barnard 68 lies 500 light-years from Earth.", "Each flyby lasts only minutes.",
       "But the cloud is colder than anything around it.", "Scientists have waited decades for this moment to arrive.",
       "It is the largest dark cloud this close, 6000 kilograms of dust every second.", "Scientists want to map it.",
       "The whole system is falling inward together.", "Each pass maps a new strip of ice.", "It ends in 2030."]


def test_catalog_names_are_not_numbers():
    assert director.number_info("Barnard 68 lies in Ophiuchus.") is None
    assert director.number_info("Voyager 1 sits one light-day away.") is None
    assert director.number_info("Apollo 17 brought back 110 kilograms.")["display"] == "110 kg"
    assert director.number_info("NASA will fly past Europa 49 times.")["value"] == 49
    assert director.trivial(director.number_info("It is 1 away."))


def test_rotation_changes_effects_between_videos():
    tm = timings(TXT)
    cuts = [k * 1.3 for k in range(1, int(tm["duration"] / 1.3))]
    hist, seen = [], []
    for k in range(4):
        rot = director.Rotation(f"a12{k:02d}-test", hist)
        p = director.plan_short({"sources_full": []}, tm, cut_times=cuts, rot=rot)
        eff = [i["effect"] for i in p["inserts"]]
        assert "charts" not in eff or k == 0 or "charts" not in seen[-1]   # never the same number scene twice in a row
        for a, b in zip(p["inserts"], p["inserts"][1:]):
            assert a["t1"] <= b["t0"]
        hist.append(eff + [e for _, e in p["transitions"]])
        seen.append(eff)
    used = {e for s in seen for e in s}
    # 4 Shorts use clearly more than the 5 scenes of before
    assert len(used) >= 8, used
    assert "COSMOS9" not in str(seen)


def test_history_roundtrip(tmp_path):
    f = tmp_path / "h.jsonl"
    director.record("a1", "short", ["charts", "whip"], f)
    director.record("lf-x", "long", ["vertigo"], f)
    assert director.load_history("short", f) == [["charts", "whip"]]


def test_srt_digits_hindi_arabic():
    import srt_translate as st
    assert st.digits("٤٤٥ سنة") == ["445"] and st.digits("४४५ वर्ष") == ["445"]
    assert {"hi", "ar"} <= set(st.DEFAULT.split(",")) and {"hi", "ar"} <= set(st.NAMES)


def test_even_srt_and_tracks(tmp_path):
    import captions_fmt
    import yt_captions
    srt = captions_fmt.even_srt("One two three. Four five six seven.", 10.0)
    assert srt.startswith("1\n00:00:00,000 --> ") and "00:00:10,000" in srt
    for n in ("a1.srt", "a1.hi.srt", "a1.ar.srt", "a1_social.mp4"):
        (tmp_path / n).write_text("x")
    assert set(yt_captions.tracks(tmp_path, "a1")) == {"en", "hi", "ar"}


def test_wide_text_detector():
    import numpy as np
    from PIL import Image, ImageDraw
    import clip_full
    from common import font
    im = Image.new("L", (1920, 1080), 30)
    ImageDraw.Draw(im).text((300, 480), "445 YEARS IN TRANSIT", font=font("display", 120, 700), fill=245)
    g = np.asarray(im.resize((480, 270)))
    assert clip_full.wide_text(g)
    rng = np.random.default_rng(1)
    stars = np.full((270, 480), 20, np.uint8)
    stars[rng.integers(0, 270, 400), rng.integers(0, 480, 400)] = 255
    assert not clip_full.wide_text(stars)
