import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import experiments as ex  # noqa: E402
import trend_scout as ts  # noqa: E402
import variants as vv  # noqa: E402

LIB = ts.load_formats()


def test_plan_uses_variant_format_and_hook(tmp_path, monkeypatch):
    ideas = tmp_path / "ideas.json"
    ideas.write_text(json.dumps([
        {"id": "old-1", "format": "myth_number", "priority": 2, "created": "2026-12-01", "hint": "plain follow-up"},
        {"id": "vv-abc-1", "format": "quiz_guess", "hook": "comparison", "priority": 3, "created": "2026-12-08",
         "hint": "visual variant", "picked_by": "jev"}]), "utf-8")
    monkeypatch.setattr(ex, "LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(ex, "IDEAS", ideas)
    monkeypatch.setattr(ex, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(ts, "SKY", tmp_path / "none.json")
    p = ex.plan(date(2026, 12, 20), evergreen=True, seed="1")
    assert p["idea"] == "vv-abc-1" and p["format"] == "quiz_guess" and p["hook"] == "comparison"
    assert p["source"] == "variante" and p["topic"] == "visual variant"


def test_more_variants_for_visual_winners():
    st = {**vv.DEFAULT, "visual_weight": 1.0, "max_variants": 6}
    assert vv.n_variants(3.0, 0.9, st) > vv.n_variants(3.0, 0.5, st) > vv.n_variants(1.9, 0.5, st) - 1
    st["visual_weight"] = 0.0   # data says visual does not pay: no bonus
    assert vv.n_variants(3.0, 0.9, st) == vv.n_variants(3.0, 0.5, st)


def test_visual_weight_follows_data():
    up = {"all": {"n": 30, "rho": 0.5}, "youtube": {"n": 30, "rho": 0.5}, "instagram": {"n": 20, "rho": 0.5}}
    down = {k: {**v, "rho": -0.5} for k, v in up.items()}
    assert vv.new_weight(0.5, up) > 0.5 > vv.new_weight(0.5, down)
    assert vv.new_weight(0.5, {"all": {"n": 2, "rho": None}, "youtube": {"n": 2, "rho": None}}) == 0.5


def test_candidates_differ_and_pick_is_diverse(monkeypatch):
    monkeypatch.setattr(vv, "_jev", lambda: None)
    it = {"title": "This Planet Is Barely Bigger Than Our Moon", "text": "This Planet Is Barely Bigger Than Our Moon"}
    cands = vv.candidates(it, LIB, {}, {})
    assert cands and all(LIB["formats"][c["format"]].get("evergreen") for c in cands)
    chosen = vv.pick(it, cands, 3, LIB)
    assert len(chosen) == 3 and len({c["format"] for c in chosen}) == 3


def test_feedback_adapts(monkeypatch):
    rows = [{"title": f"t{k}", "score": 1.6, "views": 300, "labels": {"idea": f"vv-x-{k}"}} for k in range(3)]
    monkeypatch.setattr(ex, "scored_shorts", lambda today: rows)
    st = dict(vv.DEFAULT)
    vv.feedback(st, date(2026, 12, 20))
    assert st["threshold"] < vv.DEFAULT["threshold"] and st["max_variants"] == vv.DEFAULT["max_variants"] + 1
    rows[:] = [{**r, "score": 0.5} for r in rows] + [{"title": "t9", "score": 0.4, "views": 50, "labels": {"idea": "vv-y-1"}}]
    st = dict(vv.DEFAULT)
    vv.feedback(st, date(2026, 12, 20))
    assert st["threshold"] > vv.DEFAULT["threshold"] and st["max_variants"] == vv.DEFAULT["max_variants"] - 1
