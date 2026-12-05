"""Jev in the pipelines: fail open, news order, fact gate, and the free writers chain (no network)."""
import os
import sys
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video" / "ytf"))
import jev  # noqa: E402


class R:
    def __init__(self, code, body):
        self.status_code, self._b, self.text = code, body, str(body)

    def json(self):
        return self._b


def fresh(tmp_path):
    jev._calls, jev._dead = 0, False
    jev.LOG = tmp_path / "jev-log.jsonl"


def test_no_key_is_a_no_op(tmp_path):
    fresh(tmp_path)
    items = [{"title": "a", "summary": "b"}]
    with mock.patch.dict(os.environ, {}, clear=True), mock.patch("requests.post") as post:
        assert jev.rank_news(items) == items and "jev" not in items[0]
        assert jev.supported("x", "y") is None
        post.assert_not_called()


def test_switch_off(tmp_path):
    fresh(tmp_path)
    with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "k", "JEV_ENABLED": "false"}, clear=True):
        assert not jev.available()


def test_errors_fail_open(tmp_path):
    fresh(tmp_path)
    with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "k"}, clear=True), mock.patch("time.sleep"):
        with mock.patch("requests.post", side_effect=requests.ConnectionError()):
            assert jev.score_items(["a"], "q", ["lo", "hi"]) is None
        with mock.patch("requests.post", return_value=R(401, {"error": "bad key"})):
            assert jev.check_items(["a"], "q") is None
        assert not jev.available()   # a refused key switches Jev off for the run


def test_rank_news_scores(tmp_path):
    fresh(tmp_path)

    def post(url, json, timeout, headers):  # noqa: A002
        qs = json["questions"]
        if next(iter(qs.values()))["type"] == "score":
            return R(200, {"model": "jev", "answers": {"i0": {"score": 0.0}, "i1": {"score": 4.0}}})
        return R(200, {"model": "jev", "answers": {"i0": {"noul": 0.02}, "i1": {"noul": 0.97}}})

    items = [{"title": "NASA awards contract", "summary": "x"}, {"title": "Webb finds water", "summary": "y"}]
    with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "k"}, clear=True), mock.patch("requests.post", post):
        jev.rank_news(items)
    assert items[0]["jev"] == 0.0 and items[1]["jev"] == 1.0
    assert items[0]["jev_space"] == 0.02 and items[1]["jev_space"] == 0.97
    assert (tmp_path / "jev-log.jsonl").read_text().count('"ok": true') == 2


def test_call_cap(tmp_path):
    fresh(tmp_path)
    jev._calls = jev.MAX_CALLS
    with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "k"}, clear=True), mock.patch("requests.post") as post:
        assert jev.supported("x", "y") is None
        post.assert_not_called()


def test_fact_gate_in_check(tmp_path, monkeypatch):
    fresh(tmp_path)
    sys.argv = ["x"]
    import auto_short as a
    monkeypatch.setattr(a, "page_text", lambda url: "The planet is 40 light-years away and 1.3 times Earth's size.")
    spec = {"narration": " ".join(["The planet is 40 light-years away and 1.3 times Earth's size."] * 6),
            "sources": [{"url": "https://science.nasa.gov/x"}], "title": "t", "headline": "h"}
    monkeypatch.setattr(a, "viral_problems", lambda s: [])
    with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "k"}, clear=True):
        with mock.patch.object(jev, "supported", return_value=0.03):
            _, problems, rep = a.check(spec)
        assert any("Jev" in p for p in problems) and "Jev" in rep
        with mock.patch.object(jev, "supported", return_value=0.9):
            _, problems, _ = a.check(spec)
        assert not any("Jev" in p for p in problems)
        with mock.patch.object(jev, "supported") as sup:
            a.check(spec, facts=False)
            sup.assert_not_called()


def test_free_writers_order():
    sys.argv = ["x"]
    import auto_short as a
    a._WRITERS.clear()
    env = {"MISTRAL_API_KEY": "m", "GROK_API_KEY": "gsk_x", "OPENROUTER_API_KEY": "o", "GITHUB_TOKEN": "g",
           "BACKUP_LLM_MODELS": "llama", "OPENROUTER_MODELS": "big:free"}
    with mock.patch.dict(os.environ, env, clear=True):
        labels = [w[0] for w in a.free_writers()]
    a._WRITERS.clear()
    assert labels == ["mistral", "groq", "openrouter", "github-models"]


def test_daily_quota_moves_to_next_provider(monkeypatch):
    sys.argv = ["x"]
    import auto_short as a
    a._SPENT.clear()
    calls = []

    def post(url, timeout, headers, json):  # noqa: A002
        calls.append(url)
        if "mistral" in url:
            return R(429, {"message": "Monthly quota exceeded"})
        return R(200, {"choices": [{"message": {"content": '{"ok": true}'}}]})

    writers = [("mistral", "https://api.mistral.ai/v1/chat/completions", "m", "a,b"),
               ("groq", "https://api.groq.com/openai/v1/chat/completions", "g", "c")]
    monkeypatch.setattr(a, "free_writers", lambda: writers)
    monkeypatch.setattr(a.claude_cli, "available", lambda: False)
    monkeypatch.setattr(a.ergo, "available", lambda: False)
    monkeypatch.setattr(a.glm, "available", lambda: False)
    with mock.patch("requests.post", post):
        out = a.backup_llm([{"role": "user", "parts": [{"text": "x"}]}])
    assert out[1] == {"ok": True}
    assert sum("mistral" in c for c in calls) == 1   # a spent quota is not retried on the second model
    a._SPENT.clear()
