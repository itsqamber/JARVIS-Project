"""Phase 17 tests: reliable AI provider, free info tools, live progress."""
import io
import json
import threading
import urllib.error
from types import SimpleNamespace

import pytest

from core.agent_loop import run_agent
from core.ai_engine import AIError, OpenAICompatibleProvider
from core.smart_provider import SmartProvider, build_smart_provider, classify, is_hard
from interface.web_app import WebBackend, WebServer
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools import info_tools
from tools.registry import ToolRegistry

NET = AIError("Cannot reach the AI service. Check your internet connection.")
RATE = AIError("Rate limit or free daily quota reached (error 429). Wait a while and try again.")
KEY = AIError("The AI service rejected the API key (error 401). Check JARVIS_AI_API_KEY in .env.")
GONE = AIError("Model or address not found (error 404). Check JARVIS_AI_MODEL in .env.")


class P:
    def __init__(self, model, script):
        self._model, self.script, self.calls = model, list(script), 0

    def chat(self, messages):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def user(text):
    return [{"role": "system", "content": "s"}, {"role": "user", "content": text}]


# ---------------------------------------------------------------- smart provider
def test_network_problems_are_retried_with_waits():
    waits = []
    fast = P("flash", [NET, NET, "ok"])
    smart = SmartProvider(fast, sleep=waits.append)
    assert smart.chat(user("hi")) == "ok" and smart.last_model == "flash"
    assert waits == [1.5, 6.0] and fast.calls == 3


def test_rate_limit_moves_to_the_backup_model():
    fast, backup = P("flash", [RATE]), P("lite", ["from backup"])
    smart = SmartProvider(fast, fallback=backup, sleep=lambda s: None)
    assert smart.chat(user("hi")) == "from backup" and smart.last_model == "lite" and fast.calls == 1


def test_wrong_key_stops_immediately_and_gone_model_moves_on():
    fast, backup = P("flash", [KEY]), P("lite", ["never"])
    with pytest.raises(AIError):
        SmartProvider(fast, fallback=backup, sleep=lambda s: None).chat(user("hi"))
    assert fast.calls == 1 and backup.calls == 0
    fast, backup = P("flash", [GONE]), P("lite", ["ok"])
    assert SmartProvider(fast, fallback=backup, sleep=lambda s: None).chat(user("hi")) == "ok"


def test_hard_requests_use_the_strong_model_and_followups_keep_it():
    fast, strong = P("flash", ["quick"]), P("pro", ["built", "done"])
    smart = SmartProvider(fast, strong=strong, sleep=lambda s: None)
    assert smart.chat(user("aaj ka weather")) == "quick" and smart.last_model == "flash"
    assert smart.chat(user("ek landing page banao")) == "built" and smart.last_model == "pro"
    assert smart.chat(user("Tool results:\n[x] OK")) == "done" and smart.last_model == "pro"
    assert is_hard("write code") and not is_hard("hello") and is_hard("x" * 400)


def test_strong_model_failure_falls_back_to_the_fast_model():
    fast, strong = P("flash", ["fast answer"]), P("pro", [RATE])
    smart = SmartProvider(fast, strong=strong, sleep=lambda s: None)
    assert smart.chat(user("make a website")) == "fast answer" and smart.last_model == "flash"


def test_when_everything_fails_the_error_names_the_models():
    smart = SmartProvider(P("flash", [NET] * 3), fallback=P("lite", [NET] * 3), sleep=lambda s: None)
    with pytest.raises(AIError) as err:
        smart.chat(user("hi"))
    assert "tried: flash, lite" in str(err.value)


def test_real_provider_error_messages_are_classified_correctly(monkeypatch):
    attempts = []

    class Resp:
        def __init__(self, payload):
            self._d = json.dumps(payload).encode()

        def read(self):
            return self._d

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        attempts.append(1)
        if len(attempts) < 3:
            raise urllib.error.URLError("connection reset")
        return Resp({"choices": [{"message": {"content": "  hello  "}}]})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    real = OpenAICompatibleProvider("http://x/v1", "m", "k")
    assert SmartProvider(real, sleep=lambda s: None).chat(user("hi")) == "hello" and len(attempts) == 3
    for code, kind in ((401, "auth"), (429, "rate"), (404, "model"), (503, "transient")):
        def boom(req, timeout=None, code=code):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"body"))
        monkeypatch.setattr("urllib.request.urlopen", boom)
        with pytest.raises(AIError) as err:
            real.chat(user("hi"))
        assert classify(str(err.value)) == kind


def test_build_smart_provider_reads_the_optional_models(monkeypatch):
    settings = SimpleNamespace(ai_provider="gemini", ai_model="a", ai_api_key="k")
    monkeypatch.setenv("JARVIS_AI_STRONG_MODEL", "b")
    monkeypatch.setenv("JARVIS_AI_FALLBACK_MODEL", "a")  # same as main: ignored
    smart = build_smart_provider(settings)
    assert smart.strong._model == "b" and smart.fallback is None and smart.fast._model == "a"
    with pytest.raises(AIError):
        build_smart_provider(SimpleNamespace(ai_provider="none", ai_model="", ai_api_key=""))


# ---------------------------------------------------------------- info tools
def fake_json(table):
    def get(url, timeout=15.0):
        for needle, value in table.items():
            if needle in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError("unexpected url " + url)
    return get


def test_weather_report(monkeypatch):
    monkeypatch.setattr(info_tools, "_get_json", fake_json({
        "geocoding": {"results": [{"name": "Bahawalpur", "country": "Pakistan", "latitude": 29.4, "longitude": 71.7}]},
        "forecast": {"current": {"temperature_2m": 18.5, "apparent_temperature": 17, "relative_humidity_2m": 40, "wind_speed_10m": 9, "weather_code": 61},
                     "daily": {"time": ["2026-12-20", "2026-12-21", "2026-12-22"], "temperature_2m_min": [8, 9, 7], "temperature_2m_max": [20, 21, 19], "precipitation_probability_max": [60, 10, 0]}}}))
    out = info_tools.weather("")
    assert "Bahawalpur, Pakistan: rain, 18.5 C" in out and "2026-12-21: 9 to 21 C, rain chance 10%" in out


def test_weather_unknown_city_and_failure(monkeypatch):
    monkeypatch.setattr(info_tools, "_get_json", fake_json({"geocoding": {"results": []}}))
    assert "not found" in info_tools.weather("Nowhereville")
    monkeypatch.setattr(info_tools, "_get_json", fake_json({"geocoding": OSError("offline")}))
    assert "failed" in info_tools.weather("Lahore")


def test_default_city_can_be_configured(monkeypatch):
    monkeypatch.delenv("JARVIS_CITY", raising=False)
    assert info_tools.default_city() == "Bahawalpur"
    monkeypatch.setenv("JARVIS_CITY", "Lahore")
    assert info_tools.default_city() == "Lahore"


def test_prayer_times(monkeypatch):
    monkeypatch.setattr(info_tools, "_get_json", fake_json({"aladhan": {"data": {"timings": {"Fajr": "05:41 (PKT)", "Sunrise": "07:05", "Dhuhr": "12:15", "Asr": "15:10", "Maghrib": "17:20", "Isha": "18:45"}, "date": {"readable": "20 Dec 2026"}}}}))
    out = info_tools.prayer_times("Lahore")
    assert "Fajr 05:41" in out and "Isha 18:45" in out and "20 Dec 2026" in out


@pytest.mark.parametrize("expr,expected", [("15*2400/100", "= 360"), ("sqrt(144)+2^3", "= 20"), ("1,000*3", "= 3000"), ("round(10/3, 2)", "= 3.33")])
def test_calculator_results(expr, expected):
    assert expected in info_tools.calculate(expr)


@pytest.mark.parametrize("expr", ["__import__('os').system('dir')", "open('x')", "10**10**10", "(10**1000)**1000", "1/0", "", "a+1", "lambda: 1"])
def test_calculator_refuses_anything_unsafe(expr):
    assert "could not calculate" in info_tools.calculate(expr) or "Give a maths" in info_tools.calculate(expr)


def test_currency(monkeypatch):
    monkeypatch.setattr(info_tools, "_get_json", fake_json({"open.er-api": {"rates": {"PKR": 280.5}, "time_last_update_utc": "Sun, 20 Dec 2026 00:02:31 +0000"}}))
    out = info_tools.convert_currency("100", "usd", "pkr")
    assert "100 USD = 28,050.00 PKR" in out
    assert "3-letter" in info_tools.convert_currency(5, "dollar", "PKR") and "number" in info_tools.convert_currency("abc", "USD", "PKR")


def test_wikipedia(monkeypatch):
    monkeypatch.setattr(info_tools, "_get_json", fake_json({
        "w/api.php": ["q", ["Imran Khan"], [], []],
        "page/summary": {"title": "Imran Khan", "extract": "A Pakistani cricketer.", "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Imran_Khan"}}}}))
    out = info_tools.wiki("imran khan")
    assert out.startswith("Imran Khan") and "cricketer" in out and "wikipedia.org" in out


def test_info_tools_are_registered_as_low_risk():
    reg = ToolRegistry(AuditLog(MemoryStore(":memory:")), EmergencyStop())
    info_tools.register_info_tools(reg)
    assert reg.names() == ["calculate", "convert_currency", "prayer_times", "weather", "wiki"]
    assert all(t.risk is Risk.LOW for t in reg._tools.values())


# ---------------------------------------------------------------- progress, meta, prompt
class Fake:
    last_model = "model-x"

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def chat(self, messages):
        self.sent.append(messages)
        return self.replies.pop(0)


def make_backend(tmp_path, replies):
    settings = SimpleNamespace(data_dir=tmp_path, approved_dirs=(tmp_path,), ai_provider="fake", ai_model="m", ai_api_key="")
    return WebBackend(settings, provider=Fake(replies))


def test_agent_reports_progress():
    reg = ToolRegistry(AuditLog(MemoryStore(":memory:")), EmergencyStop())
    reg.register("calculate", "maths", Risk.LOW, lambda expression: "= 4")
    steps = []
    replies = ['TOOL_CALL: {"tool": "calculate", "args": {"expression": "2+2"}}', "Four."]
    run_agent(lambda t: replies.pop(0), reg, "2+2?", on_progress=steps.append)
    assert steps[0].startswith("Soch") and any("calculate(expression=2+2)" in s for s in steps) and "jawab" in steps[-1]


def test_chat_returns_model_meta_and_knows_the_city(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_CITY", "Lahore")
    backend = make_backend(tmp_path, ['TOOL_CALL: {"tool": "calculate", "args": {"expression": "2+2"}}', "Chaar."])
    out = backend.handle_text("2+2 kitne hote hain?")
    assert out["reply"] == "Chaar." and out["meta"]["model"] == "model-x" and out["meta"]["secs"] >= 0
    assert out["events"][0]["tool"] == "calculate" and "= 4" in out["events"][0]["output"]
    assert "city is Lahore" in backend.assistant._provider.sent[0][0]["content"]
    assert backend.progress()["steps"] and backend.progress()["busy"] is False
    backend.close()


def test_progress_and_meta_over_http(tmp_path):
    backend = make_backend(tmp_path, ["Salam!"])
    srv = WebServer(backend, port=0, token="t" * 32)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        import http.client

        def call(method, path, body=None):
            conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
            conn.request(method, path, body=json.dumps(body) if body is not None else None,
                         headers={"X-Token": "t" * 32, "Content-Type": "application/json"})
            r = conn.getresponse()
            data = json.loads(r.read())
            conn.close()
            return r.status, data

        assert call("POST", "/api/chat", {"text": "hi"})[1]["meta"]["model"] == "model-x"
        status, data = call("GET", "/api/progress")
        assert status == 200 and data["steps"][0].startswith("Soch") and data["busy"] is False
    finally:
        srv.close()
        thread.join(timeout=2)
        backend.close()
