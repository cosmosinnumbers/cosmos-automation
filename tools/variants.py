"""Visual variant multiplier (owner 08/12/2026: "più visual indica che il video e l'argomento possiamo fare più
varianti e andare ancora più virali"; "Jev decide da solo, filtra e fa ricerca"; "aggiusta man mano in base ai dati").

  python tools/variants.py run [--dry-run] [--date YYYY-MM-DD]     learn + queue the variants of today's winners
  python tools/variants.py show                                    state and pending variants

Runs every day in metrics.yml right after cross_learn.py (same items, same scores). No human step.

1. Items = the cross-channel contents of tools/cross_learn.py (one video on several channels = one item, score = times
   the channel median). Each item gets a VISUAL score 0..1 from Jev ("how strongly can this topic be shown with striking
   images, scale, zoom or motion"), cached by title in config/visual-cache.json (one Jev call per ~20 new titles).
   Without Jev (no TYPESAFE_API_KEY, JEV_ENABLED=false, any error) a keyword heuristic gives the score.
2. Does visual pay? Every day the Spearman correlation between visual score and item score is measured per channel
   (YouTube, Instagram, all). The visual weight (0..1) follows the data: today's correlation, smoothed with the old
   weight (70/30), clamped to 0..1. If visual stops paying, it stops counting.
3. A winner = item score >= threshold (adaptive, starts at 1.8x), published in the last 21 days, never varied.
   Number of variants = 1, +1 if score >= 2.5x, +1 or +2 for a visual topic (visual >= 0.7 / 0.85, scaled by the
   visual weight), capped by max_variants (adaptive). Most visual winners first; at most max_pending variants waiting.
4. Candidates: every (format, hook, angle) that differs from the original (format library of config/formats.json,
   formats that "perde" in experiments-state are left out, visual angles below). Jev scores each candidate's viral
   potential and checks that it is a genuinely different video that is still visual; the best pass into
   queues/ideas.json (priority 3: ahead of the plain follow-ups) with format, hook and angle. tools/experiments.py plan
   uses them for the next Shorts (format + hook of the idea), auto_short writes them, record() marks them used.
   Without Jev: cross_learn.predict() + the format/hook arm means rank them.
5. Feedback: variants carry ids "vv-..."; their Shorts are scored 48 h+ later like every Short
   (experiments.scored_shorts). Mean variant score >= 1.2 over 3+ -> threshold -0.1 (min 1.3), max_variants +1
   (max 6); < 0.8 over 4+ -> threshold +0.2 (max 3.0), max_variants -1 (min 1). State: config/variants-state.json,
   report: reports/varianti-<date>.md. Unused variants expire after 14 days (the trend moves on).
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "video"))
import cross_learn as cl  # noqa: E402
import experiments as ex  # noqa: E402

STATE = ROOT / "config" / "variants-state.json"
CACHE = ROOT / "config" / "visual-cache.json"
IDEAS = ex.IDEAS
REPORTS = ROOT / "reports"
MAX_AGE, EXPIRE_DAYS, MIN_VIEWS = 21, 14, 50
DEFAULT = {"threshold": 1.8, "max_variants": 4, "max_pending": 8, "visual_weight": 0.5}

ANGLES = {   # visual angles: each one is a different way to SHOW the same subject
    "zoom_out": "Start on something human-sized and zoom out step by step to the subject, each step a bigger scale.",
    "side_by_side": "Show the subject side by side with something familiar (Earth, a city, a car) at true scale.",
    "pov": "Put the viewer there in first person: what you would see, feel and measure standing on/next to it.",
    "journey": "Tell it as a journey or timelapse: the trip, the motion or the change over time, with a running counter.",
    "before_after": "Show a before and after, or then and now, with one measured number for each frame.",
    "myth_vs_image": "Open on the picture most people have in mind, then reveal the real image and the measured number.",
}

VISUAL_LEVELS = [
    "Abstract or text-only: hard to show except with words or charts",
    "Some imagery possible but generic stock (a telescope, a scientist, a logo)",
    "Clear subject with real images (a planet photo, a spacecraft render)",
    "Strongly visual: a striking image or motion people can picture instantly (a rover on Mars, a size comparison)",
    "Made for the eye: a scale comparison, zoom, journey or spectacle that animates itself and stops the scroll on sight",
]
VARIANT_LEVELS = [
    "Weak: a viewer who saw the original would skip it",
    "Fine but forgettable",
    "Good: a fresh hook on a subject the audience already loved",
    "Strong: a different way to SEE the subject that would stop the scroll again",
    "Jaw-dropping: the kind of variant that outperforms the original",
]
VISUAL_WORDS = re.compile(r"size|scale|bigger|wider|largest|zoom|far|light-?year|journey|flew|drive|rover|moon|sun|mars|"
                          r"saturn|jupiter|planet|nebula|galaxy|meteor|swell|crash|falling|spins?|cloud|ranked|"
                          r"vs\b|times|fits?|see\b|visible|photo|image", re.I)


def jload(p: Path, default):
    return ex.jload(p, default)


def heuristic_visual(title: str) -> float:
    hits = len(set(m.lower() for m in VISUAL_WORDS.findall(title or "")))
    return round(min(0.95, 0.45 + 0.12 * hits), 3)


def _jev():
    try:
        from ytf import jev
        return jev if jev.available() else None
    except Exception:  # noqa: BLE001
        return None


def visual_scores(titles: list[str], cache: dict) -> dict:
    """{title: visual 0..1}: cache first, Jev for the new ones (20 per call), heuristic when Jev is off."""
    new = [t for t in dict.fromkeys(titles) if t not in cache]
    jev = _jev()
    for k in range(0, len(new), 20):
        chunk = new[k:k + 20]
        got = jev.score_items(chunk, "How VISUAL is this space video topic: how strongly can it be shown with striking "
                              "images, animation, scale comparisons or motion, rather than told with words?",
                              VISUAL_LEVELS, "Titles of short vertical videos (YouTube Shorts / Instagram Reels) of "
                              "'Cosmos in Numbers', a faceless space channel.", "visual-score") if jev else None
        for t, v in zip(chunk, got or [None] * len(chunk)):
            cache[t] = {"v": round(v, 3), "by": "jev"} if v is not None else {"v": heuristic_visual(t), "by": "regole"}
    return {t: cache[t]["v"] for t in titles}


def spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) < 6:
        return None
    rk = lambda v: {i: r for r, i in enumerate(sorted(range(len(v)), key=lambda i: v[i]))}
    a, b = rk(x), rk(y)
    try:
        return round(statistics.correlation([a[i] for i in range(len(x))], [b[i] for i in range(len(y))]), 3)
    except statistics.StatisticsError:
        return None


def visual_pays(items: list[dict]) -> dict:
    """Correlation between visual and performance, overall and per channel (items with >= MIN_VIEWS views)."""
    it = [i for i in items if i["views"] >= MIN_VIEWS]
    out = {"all": {"n": len(it), "rho": spearman([i["vis"] for i in it], [i["score"] for i in it])}}
    for ch in ("youtube", "instagram"):
        g = [i for i in it if ch in i["channels"]]
        out[ch] = {"n": len(g), "rho": spearman([i["vis"] for i in g], [i["channels"][ch] for i in g])}
    return out


def new_weight(old: float, pays: dict) -> float:
    """Visual weight follows the data: IG and YT correlations (weighted by n), smoothed 70/30 with the old weight."""
    pts = [(v["rho"], v["n"]) for k, v in pays.items() if k != "all" and v["rho"] is not None]
    if not pts:
        return old
    rho = sum(r * n for r, n in pts) / sum(n for _, n in pts)
    target = max(0.0, min(1.0, 0.5 + rho))     # rho 0 -> 0.5 (neutral), rho +0.5 -> 1, rho -0.5 -> 0
    return round(0.7 * old + 0.3 * target, 3)


def n_variants(score: float, vis: float, st: dict) -> int:
    n = 1 + (score >= 2.5)
    w = st["visual_weight"]
    n += round(2 * w) if vis >= 0.85 else round(1 * w) if vis >= 0.7 else 0
    return max(1, min(st["max_variants"], n))


def item_key(it: dict) -> str:
    yt = [p["id"] for p in it["posts"] if p["channel"] == "youtube"]
    return (yt or [it["posts"][0]["id"]])[0]


def candidates(it: dict, lib: dict, xstate: dict, weights: dict) -> list[dict]:
    """Every (format, hook) that differs from the original, each with a rotating visual angle, best prior first
    (learned theme/format/hook means): Jev then judges the top 24."""
    lab = cl.labels(it["text"])
    f0, h0 = (lab["format"] or [None])[0], (lab["hook"] or [None])[0]
    fm, hk = xstate.get("formats") or {}, xstate.get("hooks") or {}
    losers = {k for k, v in fm.items() if v.get("decision") == "perde"}
    fmts = [f for f, v in lib["formats"].items() if f not in losers and f not in ("sky_tonight", "audience_question")
            and v.get("evergreen")]   # evergreen: the hint becomes the real topic, no news of the day needed
    rot = int(hashlib.md5(it["title"].encode()).hexdigest(), 16)
    angles = list(ANGLES)
    out = []
    for f in fmts:
        for h in lib["hooks"]:
            if f == f0 and h == h0:
                continue
            prior = (cl.predict(f"{it['text']} {lib['formats'][f]['label']}", weights)
                     + fm.get(f, {}).get("mean", 1.0) + hk.get(h, {}).get("mean", 1.0)) / 3
            out.append({"format": f, "hook": h, "angle": angles[(rot + len(out)) % len(angles)], "prior": round(prior, 3)})
    out.sort(key=lambda c: -c["prior"])
    return out[:24]


def describe(it: dict, c: dict, lib: dict) -> str:
    return (f"Original hit: '{it['title']}'. Variant: format {lib['formats'][c['format']]['label']} "
            f"({lib['formats'][c['format']]['writer'][:160]}); hook {lib['hooks'][c['hook']]['label']}; "
            f"visual angle: {ANGLES[c['angle']]}")


def pick(it: dict, cands: list[dict], n: int, lib: dict) -> list[dict]:
    """Jev scores + filters the candidates; without Jev, the learned weights rank them."""
    jev = _jev()
    texts = [describe(it, c, lib) for c in cands]
    viral = jev.score_items(texts, "How likely is this VARIANT of our hit video to go viral again with the same "
                            "audience?", VARIANT_LEVELS, "Cosmos in Numbers: faceless space Shorts/Reels built on real "
                            "measured numbers, animated counters and scale comparisons.", "variant-viral") if jev else None
    fresh = jev.check_items(texts, "Is this variant a genuinely different video from the original hit (new way to show "
                            "it, not a re-upload with a new title) and still strongly visual?",
                            "Different and visual", "Same video again, or not visual", purpose="variant-check") if jev else None
    for k, c in enumerate(cands):
        prior = c["prior"]
        if viral is not None:
            c["jev"] = round(viral[k], 3)
            c["jev_fresh"] = round(fresh[k], 3) if fresh is not None else None
            c["rank"] = 0.6 * viral[k] + 0.2 * (fresh[k] if fresh is not None else 0.5) + 0.2 * min(1.0, prior / 2)
        else:
            c["rank"] = min(1.0, prior / 2)
        c["by"] = "jev" if viral is not None else "regole"
    ok = [c for c in cands if c.get("jev_fresh") is None or c["jev_fresh"] >= 0.4]
    ok.sort(key=lambda c: -c["rank"])
    out, used_f, used_h, used_a = [], set(), set(), set()
    for strict in (True, False):   # one variant per format and, if possible, per hook: different videos, not copies
        for c in ok:
            if c in out or c["format"] in used_f or (strict and (c["hook"] in used_h or c["angle"] in used_a)):
                continue
            used_f.add(c["format"])
            used_h.add(c["hook"])
            used_a.add(c["angle"])
            out.append(c)
            if len(out) >= n:
                return out
    return out


def feedback(st: dict, today: date) -> dict:
    """Scores of the Shorts made from variants -> adapt threshold and max_variants."""
    rows = [r for r in ex.scored_shorts(today) if str(r["labels"].get("idea", "")).startswith("vv-")]
    fb = {"n": len(rows), "mean": round(statistics.mean(r["score"] for r in rows), 2) if rows else None,
          "shorts": [{k: r[k] for k in ("title", "score", "views")} | {"idea": r["labels"].get("idea")} for r in rows][-10:]}
    if rows and len(rows) >= 3 and fb["mean"] >= 1.2:
        st["threshold"] = round(max(1.3, st["threshold"] - 0.1), 2)
        st["max_variants"] = min(6, st["max_variants"] + 1)
        fb["action"] = "le varianti rendono: soglia giù, più varianti"
    elif rows and len(rows) >= 4 and fb["mean"] < 0.8:
        st["threshold"] = round(min(3.0, st["threshold"] + 0.2), 2)
        st["max_variants"] = max(1, st["max_variants"] - 1)
        fb["action"] = "le varianti non rendono: soglia su, meno varianti"
    else:
        fb["action"] = "dati insufficienti o nella media: invariato"
    return fb


def run(today: date, dry: bool = False) -> dict:
    st = {**DEFAULT, **{k: v for k, v in jload(STATE, {}).items() if k in DEFAULT}}
    lib = ex.ts.load_formats()
    xstate = jload(ex.STATE, {})
    weights = jload(cl.OUT, {})
    posts = cl.latest_posts(today)
    cl.score_posts(posts)
    items = cl.group_items(posts)
    cache = jload(CACHE, {})
    vis = visual_scores([it["title"] for it in items], cache)
    for it in items:
        it["vis"] = vis[it["title"]]
    pays = visual_pays(items)
    st["visual_weight"] = new_weight(st["visual_weight"], pays)
    fb = feedback(st, today)

    ideas = jload(IDEAS, [])
    for i in ideas:   # unused variants expire: the trend has moved on
        if str(i.get("id", "")).startswith("vv-") and not i.get("used") and not i.get("expired") and \
                (today - date.fromisoformat(i["created"])).days > EXPIRE_DAYS:
            i["expired"] = today.isoformat()
            i["used"] = "scaduta"
    done = {i.get("variant_of") for i in ideas}
    pending = sum(1 for i in ideas if str(i.get("id", "")).startswith("vv-") and not i.get("used"))
    room = max(0, st["max_pending"] - pending)
    winners = [it for it in items if it["score"] >= st["threshold"] and it["views"] >= MIN_VIEWS
               and (today - it["published"].date()).days <= MAX_AGE and item_key(it) not in done]
    # the most visual winners first (as much as visual has paid off so far), then the strongest
    winners.sort(key=lambda it: -(it["score"] * (1 + st["visual_weight"] * (it["vis"] - 0.5) * 2)))
    new, plans = [], []
    for it in winners:
        if room <= 0:
            break
        n = min(room, n_variants(it["score"], it["vis"], st))
        chosen = pick(it, candidates(it, lib, xstate, weights), n, lib)
        key = item_key(it)
        plans.append({"title": it["title"], "score": it["score"], "vis": it["vis"], "n": n, "chosen": chosen})
        for k, c in enumerate(chosen, 1):
            new.append({"id": f"vv-{key}-{k}", "from": it["title"], "from_id": key, "variant_of": key,
                        "format": c["format"], "hook": c["hook"], "angle": c["angle"], "priority": 3,
                        "created": today.isoformat(), "score_from": it["score"], "visual": it["vis"],
                        "jev": c.get("jev"), "picked_by": c["by"],
                        "hint": f"Our video '{it['title']}' did {it['score']}x our median and is a very visual subject. "
                                f"Make a VARIANT of it, not a copy: same subject, new way to show it. {ANGLES[c['angle']]} "
                                "NEW measured numbers from primary sources, never the same sentences or the same headline."})
        room -= len(chosen)
    st.update(updated=today.isoformat(), visual_pays=pays, feedback=fb,
              top_visual=[{"title": it["title"], "score": it["score"], "vis": it["vis"], "views": it["views"]}
                          for it in sorted(items, key=lambda it: -it["score"]) if it["views"] >= MIN_VIEWS][:8])
    out = {"state": st, "new": new, "plans": plans, "pending_before": pending}
    if not dry:
        ex.jsave(CACHE, cache)
        ex.jsave(STATE, st)
        if new or any(i.get("expired") == today.isoformat() for i in ideas):
            ex.jsave(IDEAS, ideas + new)
        REPORTS.mkdir(exist_ok=True)
        (REPORTS / f"varianti-{today.isoformat()}.md").write_text(report(out, lib), "utf-8")
    return out


def report(o: dict, lib: dict) -> str:
    st = o["state"]
    p = st["visual_pays"]
    rho = lambda k: f"{p[k]['rho']} su {p[k]['n']}" if p[k]["rho"] is not None else f"n/d ({p[k]['n']})"
    L = [f"# Varianti dei video più visual ({st['updated']})", "",
         "Visual = quanto l'argomento si può MOSTRARE (scala, zoom, viaggio, immagini), giudicato da Jev (0-1). "
         "Correlazione di Spearman tra visual e punteggio (1 = sale insieme, 0 = nessun legame):", "",
         f"- tutti i canali: {rho('all')}; YouTube: {rho('youtube')}; Instagram: {rho('instagram')}",
         f"- peso del visual nelle scelte (si aggiorna ogni giorno con i dati): {st['visual_weight']}",
         f"- soglia vincitore: {st['threshold']}x la mediana; varianti massime per vincitore: {st['max_variants']}; "
         f"in coda al massimo {st['max_pending']}", "",
         "## Varianti messe in coda oggi"]
    if not o["plans"]:
        L.append(f"- nessuna (vincitori nuovi assenti o coda piena: {o['pending_before']} in attesa)")
    for pl in o["plans"]:
        L.append(f"- **{pl['title']}** ({pl['score']}x, visual {pl['vis']}): {len(pl['chosen'])} varianti")
        for c in pl["chosen"]:
            j = f", Jev {c['jev']}" if c.get("jev") is not None else ""
            L.append(f"  - {lib['formats'][c['format']]['label']} + hook {lib['hooks'][c['hook']]['label']} + "
                     f"angolo {c['angle']}{j}")
    fb = st["feedback"]
    L += ["", "## Come stanno andando le varianti già uscite",
          f"- Short da varianti valutati: {fb['n']}, punteggio medio {fb['mean']}; decisione: {fb['action']}"]
    L += [f"  - {s['title']}: {s['score']}x, {s['views']} views" for s in fb["shorts"]]
    L += ["", "## I migliori contenuti (punteggio e visual)"]
    L += [f"- {t['title']}: {t['score']}x, visual {t['vis']}, {t['views']} views" for t in st["top_visual"]]
    return "\n".join(L) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    cmd = a[0] if a else "run"
    today = date.fromisoformat(a[a.index("--date") + 1]) if "--date" in a else date.today()
    if cmd == "run":
        o = run(today, "--dry-run" in a)
        print(report(o, ex.ts.load_formats()))
    elif cmd == "show":
        print(json.dumps(jload(STATE, {}), ensure_ascii=False, indent=1))
        print(json.dumps([i for i in jload(IDEAS, []) if str(i.get("id", "")).startswith("vv-") and not i.get("used")],
                         ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
