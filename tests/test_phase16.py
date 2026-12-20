"""Phase 16 tests: smarter web chat (search tools, agent loop, site preview, uploads, power mode, server)."""
import base64
import http.client
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.agent_loop import run_agent
from core.site_blocks import html_fallback, parse_site_blocks, strip_site_blocks
from interface.web_app import WebBackend, WebServer
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools import web_tools
from tools.registry import ToolRegistry

TOKEN = "t" * 32


# ---------------------------------------------------------------- web tools
class FakeDDGS:
    def __init__(self, text_rows=None, news_rows=None, fail=False):
        self.text_rows, self.news_rows, self.fail = text_rows or [], news_rows or [], fail
        self.calls = []

    def text(self, query, max_results=5):
        self.calls.append(("text", query))
        if self.fail:
            raise RuntimeError("rate limited")
        return self.text_rows

    def news(self, query, max_results=5, timelimit=None):
        self.calls.append(("news", query, timelimit))
        return self.news_rows


def test_web_search_formats_results(monkeypatch):
    fake = FakeDDGS(text_rows=[{"title": "Cricket", "href": "https://x.test/a", "body": "Pakistan won."}])
    monkeypatch.setattr(web_tools, "_client", lambda: fake)
    out = web_tools.web_search("pakistan cricket")
    assert "1. Cricket" in out and "https://x.test/a" in out and "Pakistan won." in out


def test_news_search_uses_time_limit_and_shows_source(monkeypatch):
    fake = FakeDDGS(news_rows=[{"title": "Big news", "url": "https://n.test/1", "body": "Details", "source": "BBC", "date": "2026-12-19T10:00:00"}])
    monkeypatch.setattr(web_tools, "_client", lambda: fake)
    out = web_tools.news_search("world", days="d")
    assert "Big news (BBC, 2026-12-19)" in out and fake.calls[0] == ("news", "world", "d")


def test_search_failure_is_reported_as_text_not_exception(monkeypatch):
    monkeypatch.setattr(web_tools, "_client", lambda: FakeDDGS(fail=True))
    assert "failed" in web_tools.web_search("x").lower()
    assert web_tools.web_search("  ") == "Give a search query."


def test_register_replaces_an_older_web_search():
    reg = ToolRegistry(AuditLog(MemoryStore(":memory:")), EmergencyStop())
    reg.register("web_search", "old", Risk.MEDIUM, lambda query: "old")
    web_tools.register_web_tools(reg)
    assert reg._tools["web_search"].risk is Risk.LOW and "news_search" in reg.names()


# ---------------------------------------------------------------- site blocks
def test_site_block_with_several_files():
    text = "Hi\n```site:My Widget\n=== index.html\n<h1>x</h1>\n=== style.css\nbody{}\n```\nBye"
    name, files = parse_site_blocks(text)[0]
    assert name == "My Widget" and files == {"index.html": "<h1>x</h1>", "style.css": "body{}"}
    stripped = strip_site_blocks(text, lambda n, f: f"[{n}:{len(f)}]")
    assert "[My Widget:2]" in stripped and "<h1>" not in stripped and "Hi" in stripped and "Bye" in stripped


def test_site_block_without_file_markers_is_index_html():
    assert parse_site_blocks("```site:a\n<p>hi</p>\n```")[0][1] == {"index.html": "<p>hi</p>"}


def test_plain_html_fence_is_a_fallback_preview():
    name, files = html_fallback("Here:\n```html\n<!DOCTYPE html><html><head><title>Cafe</title></head></html>\n```")
    assert name == "Cafe" and "index.html" in files
    assert html_fallback("```html\n<p>just a snippet</p>\n```") is None


# ---------------------------------------------------------------- agent loop
def make_registry():
    reg = ToolRegistry(AuditLog(MemoryStore(":memory:")), EmergencyStop())
    reg.register("web_search", "Search. args: query", Risk.LOW, lambda query: f"found {query}")
    reg.register("fetch_url", "Read. args: url", Risk.LOW, lambda url: f"page {url}")
    return reg


class Script:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, text):
        self.prompts.append(text)
        return self.replies.pop(0)


def test_agent_can_search_then_read_a_page_then_answer():
    ask = Script(['TOOL_CALL: {"tool": "web_search", "args": {"query": "a"}}',
                  'TOOL_CALL: {"tool": "fetch_url", "args": {"url": "https://x.test"}}',
                  "Final answer."])
    answer, events = run_agent(ask, make_registry(), "news?")
    assert answer == "Final answer." and [e["tool"] for e in events] == ["web_search", "fetch_url"]
    assert "page https://x.test" in ask.prompts[2]


def test_agent_stops_after_max_rounds_and_when_stopped():
    loop = 'TOOL_CALL: {"tool": "web_search", "args": {"query": "a"}}'
    answer, events = run_agent(Script([loop] * 10), make_registry(), "x", max_rounds=2)
    assert len(events) == 2 and "TOOL_CALL" not in answer
    answer, events = run_agent(Script([loop]), make_registry(), "x", should_stop=lambda: True)
    assert "Emergency stop" in answer and events == []


# ---------------------------------------------------------------- backend
class FakeProvider:
    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def chat(self, messages):
        self.sent.append(messages)
        return self.replies.pop(0)


def make_backend(tmp_path, replies):
    settings = SimpleNamespace(data_dir=tmp_path, approved_dirs=(tmp_path,), ai_provider="fake", ai_model="m", ai_api_key="")
    return WebBackend(settings, provider=FakeProvider(replies))


def test_chat_uses_a_search_tool_and_knows_the_date(tmp_path, monkeypatch):
    monkeypatch.setattr(web_tools, "_client", lambda: FakeDDGS(news_rows=[{"title": "Headline", "url": "u", "body": "b", "source": "S", "date": "2026-12-19"}]))
    backend = make_backend(tmp_path, ['TOOL_CALL: {"tool": "news_search", "args": {"query": "world"}}', "Yeh hain khabrein."])
    out = backend.handle_text("duniya ki khabrein")
    assert out["reply"] == "Yeh hain khabrein." and out["events"][0]["tool"] == "news_search" and out["events"][0]["ok"]
    system = backend.assistant._provider.sent[0][0]["content"]
    assert "ALWAYS call news_search" in system and "news_search" in system and "2026" in system
    backend.close()


def test_site_block_is_saved_and_previewed(tmp_path):
    reply = "Ban gaya!\n```site:Chai Cafe\n=== index.html\n<h1>Chai</h1>\n=== style.css\nbody{}\n```\nPreview dekhein."
    backend = make_backend(tmp_path, [reply])
    out = backend.handle_text("website banao")
    assert out["site"] == "chai-cafe" and "<h1>" not in out["reply"] and "Preview dekhein." in out["reply"]
    assert (tmp_path / "sites" / "chai-cafe" / "style.css").is_file()
    assert backend.site_file("chai-cafe", "index.html")[1].startswith("text/html")
    assert backend.site_file("chai-cafe", "../../jarvis.db") is None and backend.site_file("nope", "index.html") is None
    backend.close()


def test_power_mode_controls_medium_tools_and_stop_switches_it_off(tmp_path):
    from tools.registry import ToolError

    backend = make_backend(tmp_path, [])
    backend.tools.register("zz_medium", "medium tool", Risk.MEDIUM, lambda: "done")
    with pytest.raises(ToolError):
        backend.tools.run("zz_medium")
    backend.set_power(True)
    assert backend.tools.run("zz_medium") == "done"
    assert backend.stop_now()["power"] is False
    with pytest.raises(ValueError):
        backend.set_power(True)
    backend.resume()
    assert backend.state()["stopped"] is False
    backend.close()


def test_upload_goes_to_the_next_message_once(tmp_path):
    backend = make_backend(tmp_path, ["ok", "ok2"])
    assert backend.upload("my notes.txt", b"hello from file") == "my_notes.txt"
    backend.handle_text("is file ko dekho")
    assert "hello from file" in backend.assistant._provider.sent[0][-1]["content"]
    backend.handle_text("aur?")
    assert "hello from file" not in backend.assistant._provider.sent[1][-1]["content"]
    with pytest.raises(ValueError):
        backend.upload("run.exe", b"MZ")
    backend.close()


# ---------------------------------------------------------------- server
@pytest.fixture
def server(tmp_path, monkeypatch):
    backend = make_backend(tmp_path, ["Salam!", "Salam!", "Salam!"])
    srv = WebServer(backend, port=0, token=TOKEN)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv, backend
    srv.close()
    thread.join(timeout=2)
    backend.close()


def req(srv, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    h = dict(headers or {})
    data = None
    if body is not None:
        data = body if isinstance(body, str) else json.dumps(body)
        h["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=h)
    resp = conn.getresponse()
    raw, headers_out = resp.read(), dict(resp.getheaders())
    conn.close()
    return resp.status, raw, headers_out


def test_page_needs_token_and_contains_it(server):
    srv, _ = server
    assert req(srv, "GET", "/")[0] == 403 and req(srv, "GET", "/?token=bad")[0] == 403
    status, raw, _ = req(srv, "GET", "/?token=" + TOKEN)
    assert status == 200 and b"JARVIS" in raw and TOKEN.encode() in raw and b"__TOKEN__" not in raw


def test_api_requires_token_and_chat_works(server):
    srv, _ = server
    assert req(srv, "POST", "/api/chat", {"text": "hi"})[0] == 401
    assert req(srv, "GET", "/api/state")[0] == 401
    ok = {"X-Token": TOKEN}
    status, raw, _ = req(srv, "POST", "/api/chat", {"text": "hi"}, ok)
    assert status == 200 and json.loads(raw)["reply"] == "Salam!"
    assert req(srv, "POST", "/api/chat", {"text": "  "}, ok)[0] == 400
    assert req(srv, "POST", "/api/chat", "not json", ok)[0] == 400
    state = json.loads(req(srv, "GET", "/api/state", headers=ok)[1])
    assert state["power"] is False and state["tools"] > 3


def test_power_stop_resume_over_http(server):
    srv, _ = server
    ok = {"X-Token": TOKEN}
    assert json.loads(req(srv, "POST", "/api/power", {"on": True}, ok)[1])["power"] is True
    assert json.loads(req(srv, "POST", "/api/stop", {}, ok)[1]) ["power"] is False
    assert req(srv, "POST", "/api/power", {"on": True}, ok)[0] == 400
    assert json.loads(req(srv, "POST", "/api/resume", {}, ok)[1])["stopped"] is False


def test_upload_over_http_and_bad_uploads(server):
    srv, _ = server
    ok = {"X-Token": TOKEN}
    blob = base64.b64encode(b"data here").decode()
    assert json.loads(req(srv, "POST", "/api/upload", {"name": "a.txt", "data": blob}, ok)[1])["name"] == "a.txt"
    assert req(srv, "POST", "/api/upload", {"name": "a.exe", "data": blob}, ok)[0] == 400
    assert req(srv, "POST", "/api/upload", {"name": "a.txt", "data": "***"}, ok)[0] == 400


def test_sites_are_served_sandboxed_and_only_with_the_token(server):
    srv, backend = server
    backend.sites.write_files("demo", {"index.html": "<h1>demo</h1>", "style.css": "body{}"})
    status, raw, headers = req(srv, "GET", f"/s/{TOKEN}/demo/index.html")
    assert status == 200 and raw == b"<h1>demo</h1>"
    assert "sandbox" in headers["Content-Security-Policy"] and "connect-src 'none'" in headers["Content-Security-Policy"]
    assert req(srv, "GET", f"/s/{TOKEN}/demo/style.css")[2]["Content-Type"].startswith("text/css")
    assert req(srv, "GET", "/s/wrong/demo/index.html")[0] == 403
    assert req(srv, "GET", f"/s/{TOKEN}/demo/..%2F..%2Fjarvis.db")[0] == 404
    assert req(srv, "GET", f"/s/{TOKEN}/missing/index.html")[0] == 404


def test_wrong_host_and_non_localhost_refused(server):
    srv, _ = server
    assert req(srv, "GET", "/?token=" + TOKEN, headers={"Host": "evil.example"})[0] == 403
    with pytest.raises(ValueError):
        WebServer(object(), host="0.0.0.0")


def test_server_hides_internal_errors(tmp_path):
    class Boom:
        def handle_text(self, text):
            raise RuntimeError("secret detail")

    srv = WebServer(Boom(), port=0, token=TOKEN)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        status, raw, _ = req(srv, "POST", "/api/chat", {"text": "x"}, {"X-Token": TOKEN})
        assert status == 500 and b"secret detail" not in raw
    finally:
        srv.close()
        thread.join(timeout=2)


def test_ui_file_is_complete():
    text = (Path(__file__).resolve().parent.parent / "interface" / "web_ui.html").read_text(encoding="utf-8")
    for marker in ("__TOKEN__", "/api/chat", "/api/upload", "sandbox=", "SpeechRecognition", "function md("):
        assert marker in text
    assert text.isascii()
