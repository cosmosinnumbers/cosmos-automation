"""The offer of the moment: one place for the seasonal sales lines (sales review 05/12/2026).

Why: 0 sales, 6 real clicks a week. Every call to action said the same thing all year ("LOOK UP, our beginner's
stargazing guide: link"), with no reason to click today. Jev (TypeSafe) scored 11 call-to-action lines for click
intent on a casual viewer (0-4): the Geminid lines with a concrete promise won ("100+ shooting stars an hour? Here
is exactly when and where" 3.00, "peak Dec 13-14 ... thin crescent ... free calendar" 2.93, "most people miss them
because they look at the wrong time" 2.68); the plain product line we used everywhere scored 2.16, gift lines 1.7-1.8.

So until the peak every call to action leads with the Geminids and the free calendar (people who go out to watch are
the buyers of a stargazing guide), then until 24/12 with the gift angle, then back to the plain lines.

Facts (checked 05/12/2026): peak night 13-14 Dec 2026 (IMO maximum ~14:00 UTC on the 14th); up to ~120 meteors an
hour under a dark sky (EarthSky/Star Walk; NASA quotes 40-50 for typical skies, hence "under dark skies"); Moon
21% lit at 02:00 UTC on the 14th, new Moon 9 Dec, first quarter 17 Dec, moonset ~20:40 in Rome and New York
(PyEphem). Source asteroid 3200 Phaethon. Radiant near Castor in Gemini, highest around 2 am local time.
"""
from __future__ import annotations

from datetime import date, datetime

PEAK = date(2026, 12, 13)        # the evening of the peak night (13 -> 14 December)
GIFT_UNTIL = date(2026, 12, 24)


def _day(today=None) -> date:
    if today is None:
        return date.today()
    return today.date() if isinstance(today, datetime) else today


def season(today=None) -> str:
    """'geminids' up to the peak night, 'gift' until Christmas Eve, '' otherwise."""
    d = _day(today)
    if date(2026, 12, 1) <= d <= date(2026, 12, 14):
        return "geminids"
    if d <= GIFT_UNTIL and d.month == 12 and d.year == 2026:
        return "gift"
    return ""


def nights_left(today=None) -> int:
    return (PEAK - _day(today)).days


def when(today=None) -> str:
    n = nights_left(today)
    return ("TONIGHT is the Geminid peak" if n == 0 else "Tomorrow night is the Geminid peak" if n == 1
            else f"{n} nights to the Geminid peak" if n > 1 else "The Geminids are still active tonight")


def cta_texts(look: str, free: str, today=None) -> list[str]:
    """Seasonal calls to action for Threads/X first replies and Facebook (links clickable). [] out of season."""
    s = season(today)
    if s == "geminids":
        w = when(today)
        return [
            f"☄️ Want to see up to 120 shooting stars an hour with no telescope? {w} (Dec 13-14). Exactly when and where to "
            f"look, free: {free}\nThe full beginner's guide to the night sky: {look}",
            f"☄️ The Geminids peak Dec 13-14: up to 120 meteors an hour under dark skies, and this year the Moon is a "
            f"thin crescent that sets by about 9 pm. Free night-by-night sky calendar: {free}\nGo further with LOOK UP: {look}",
            f"Most people miss the Geminids because they look at the wrong time. Best: after the Moon sets on Dec 13, "
            f"peaking around 2 am, no telescope. Free calendar: {free}\nLOOK UP, the beginner's guide: {look}",
        ]
    if s == "gift":
        return [
            f"🎁 Know someone who asks \"what's that star?\" every night? LOOK UP answers them for a whole year. "
            f"Instant PDF, perfect last-minute gift: {look}\nOr start free: {free}",
            f"🎁 The space gift that gets them outside: 30 nights from \"what's that bright dot?\" to finding another "
            f"galaxy with their own eyes. LOOK UP: {look}",
        ]
    return []


def caption_line(today=None) -> str:
    """One line for Instagram/TikTok-free captions where links are not clickable ("link in bio" on Instagram)."""
    s = season(today)
    if s == "geminids":
        return f"☄️ {when(today)} (Dec 13-14): up to 120 meteors an hour. When and where to look, free: link in bio"
    if s == "gift":
        return "🎁 Last-minute gift for a space lover: LOOK UP, instant PDF. Link in bio"
    return ""


def description_line(free: str, look: str, today=None) -> str:
    """First line of YouTube descriptions in season ('' otherwise)."""
    s = season(today)
    if s == "geminids":
        return f"☄️ Geminids peak Dec 13-14, up to 120 meteors an hour under dark skies. When and where to look, free: {free}"
    if s == "gift":
        return f"🎁 Last-minute gift for a space lover, instant PDF: {look}"
    return ""


# Daily Geminid facts for the Threads countdown poll (one per day, all checked: see the module docstring).
FACTS = [
    "They don't come from a comet: the Geminids are dust from 3200 Phaethon, a rocky asteroid that swings closer to "
    "the Sun than Mercury does.",
    "Each Geminid hits the air at about 35 kilometres per second. Most are smaller than a grain of sand.",
    "You don't need a telescope or binoculars: they would shrink your view. Just your eyes, 20 minutes in the dark "
    "to adapt, and no phone screen.",
    "They seem to fly out of Gemini, near the bright star Castor. You don't have to look there: they cross the whole sky.",
    "The best hours are after midnight: around 2 am Gemini is highest, so you see the most meteors.",
    "This year the Moon is only a thin crescent and sets by about 9 pm. The second half of the night is truly dark.",
    "Geminids are slower and brighter than most meteors, often yellowish, and some leave a short glowing trail.",
    "Lie back, face roughly east or straight up, and give it 30 minutes: they come in bursts, then pauses.",
]
POLL = ["Yes, alarm set ⏰", "Only if it's clear", "Too cloudy here", "What are Geminids?"]


def countdown_post(today=None) -> dict | None:
    """Threads 16:00 post during the Geminid run-up: countdown + one fact + poll (replaces the quiz)."""
    d = _day(today)
    if season(d) != "geminids" or nights_left(d) < 0:
        return None
    fact = FACTS[d.toordinal() % len(FACTS)]
    text = (f"☄️ {when(d)}: the night of Dec 13-14. Up to 120 shooting stars an hour under dark skies.\n\n"
            f"{fact}\n\nAre you going out to watch?")
    return {"text": text, "poll": POLL}
