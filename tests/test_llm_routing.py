"""Overnight work goes to the background provider; people get the fast one."""
from types import SimpleNamespace
from unittest import mock

from services import ai_insights, api_keys


def _reply(text):
    msg = SimpleNamespace(content=text)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class _Fake:
    def __init__(self, calls, text="ok", fail=False, **kw):
        self.kw, self.calls, self.text, self.fail = kw, calls, text, fail
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **body):
        self.calls.append((self.kw.get("base_url"), body))
        if self.fail:
            raise RuntimeError("down")
        return _reply(self.text)


def _env(monkeypatch):
    monkeypatch.setenv("LLM_BACKGROUND_BASE_URL", "https://node1.example.com/v1")
    monkeypatch.setenv("LLM_BACKGROUND_API_KEY", "k")
    monkeypatch.setenv("LLM_BACKGROUND_MODEL", "bonsai-2.5-27b")


def _client():
    c = ai_insights.LLMClient()
    c._active_client = lambda: c.client
    c.base_url = "https://api.literouter.com/v1"
    return c


def test_background_block_uses_background_provider(monkeypatch):
    _env(monkeypatch)
    calls = []
    monkeypatch.setattr(ai_insights.openai, "OpenAI", lambda **kw: _Fake(calls, "CSU", **kw))
    c = _client(); c.client = _Fake(calls, base_url="fast")
    with ai_insights.background_work():
        assert c.complete("peers?", temperature=0.1) == "CSU"
    base, body = calls[0]
    assert base == "https://node1.example.com/v1"
    assert body["extra_body"]["chat_template_kwargs"]["reasoning_effort"] == "xhigh"
    assert body["temperature"] >= 0.6


def test_fast_path_and_literouter_thinking_off(monkeypatch):
    _env(monkeypatch)
    calls = []
    c = _client(); c.client = _Fake(calls, base_url="fast")
    assert c.complete("hi") == "ok"
    assert calls[0][0] == "fast"
    assert calls[0][1]["extra_body"]["chat_template_kwargs"]["thinking"] is False


def test_background_failure_falls_back(monkeypatch):
    _env(monkeypatch)
    calls = []
    monkeypatch.setattr(ai_insights.openai, "OpenAI", lambda **kw: _Fake(calls, fail=True, **kw))
    c = _client(); c.client = _Fake(calls, "fallback", base_url="fast")
    with ai_insights.background_work():
        assert c.complete("x") == "fallback"
    assert [b for b, _ in calls] == ["https://node1.example.com/v1", "fast"]


def test_fast_env_override(monkeypatch):
    monkeypatch.setenv("LLM_FAST_BASE_URL", "https://api.literouter.com/v1")
    monkeypatch.setenv("LLM_FAST_API_KEY", "k")
    monkeypatch.setenv("LLM_FAST_MODEL", "deepseek-v4.1-flash:free")
    assert api_keys.get_credential()["model"] == "deepseek-v4.1-flash:free"
