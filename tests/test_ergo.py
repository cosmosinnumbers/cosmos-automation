"""Amazon Ergo provider (Bedrock OpenAI-compatible endpoint): key, JSON mode fallback, refused key (no network)."""
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video" / "ytf"))
import ergo  # noqa: E402

MSG = [{"role": "user", "parts": [{"text": "x"}]}]


class R:
    def __init__(self, code, body):
        self.status_code, self._b, self.text = code, body, str(body)

    def json(self):
        return self._b


def ok(content):
    return R(200, {"choices": [{"message": {"content": content}}]})


def setup_function():
    ergo._DEAD = False


def test_no_key_means_none():
    with mock.patch.dict(os.environ, {}, clear=True):
        assert not ergo.available() and ergo.chat(MSG) is None


def test_bedrock_url_model_and_key():
    seen = {}

    def post(url, **kw):
        seen.update(url=url, model=kw["json"]["model"], auth=kw["headers"]["Authorization"])
        return ok('{"ok": true}')

    with mock.patch.dict(os.environ, {"AWS_BEARER_TOKEN_BEDROCK": "k"}, clear=True), \
            mock.patch("requests.post", side_effect=post):
        out = ergo.chat(MSG)
    assert out[1] == {"ok": True}
    assert seen == {"url": "https://bedrock-runtime.us-west-2.amazonaws.com/openai/v1/chat/completions",
                    "model": "global.amazon.ergo-1.0", "auth": "Bearer k"}


def test_json_mode_refused_then_text():
    bodies = []
    answers = iter([R(400, {"error": "response_format"}), ok('Sure: {"ok": true} done')])

    def post(url, **kw):
        bodies.append(dict(kw["json"]))
        return next(answers)

    with mock.patch.dict(os.environ, {"ERGO_API_KEY": "k"}, clear=True), mock.patch("requests.post", side_effect=post):
        out = ergo.chat(MSG)
    assert out[1] == {"ok": True} and "response_format" in bodies[0] and "response_format" not in bodies[1]


def test_refused_key_stops_the_run():
    with mock.patch.dict(os.environ, {"ERGO_API_KEY": "k"}, clear=True), \
            mock.patch("requests.post", return_value=R(403, {"message": "no access"})) as p:
        assert ergo.chat(MSG) is None
        assert not ergo.available() and p.call_count == 1


def test_check_rejects_answer():
    with mock.patch.dict(os.environ, {"ERGO_API_KEY": "k", "ERGO_MODELS": "a,b"}, clear=True), \
            mock.patch("requests.post", side_effect=[ok('{"n": 1}'), ok('{"n": 2}')]):
        out = ergo.chat(MSG, check=lambda j: [] if j["n"] == 2 else ["bad"])
    assert out[1] == {"n": 2}
