import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import auto_clips  # noqa: E402


def test_short_paragraph_kept():
    assert auto_clips.units("One two three. Four five.") == ["One two three. Four five."]


def test_long_paragraph_split_on_sentences():
    sent = "This sentence has exactly ten words in it right here."
    p = " ".join([sent] * 12)   # 120 words, one block (261117-five-things)
    out = auto_clips.units(p)
    assert len(out) > 1
    assert " ".join(out) == p
    assert all(len(auto_clips.norm(u)) >= 12 for u in out)
