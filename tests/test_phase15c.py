"""Phase 15C tests: local web chat security and API."""
import http.client
import json
import threading

import pytest

from interface.web_hud import WebHUD

TOKEN = "t" * 32


def _handle(text):
    if text == "boom":
        raise RuntimeError("secret detail")
    return "echo:" + text


@pytest.fixture
def server():
    stopped = []
    hud = WebHUD(_handle, on_stop=lambda: stopped.append(1), port=0, token=TOKEN)
    thread = threading.Thread(target=hud.serve_forever, daemon=True)
    thread.start()
    yield hud, stopped
    hud.close()
    thread.join(timeout=2)


def _req(hud, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", hud.port, timeout=5)
    h = dict(headers or {})
    data = None
    if body is not None:
        data = body if isinstance(body, str) else json.dumps(body)
        h["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=h)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, raw


def test_page_needs_the_token(server):
    hud, _ = server
    assert _req(hud, "GET", "/")[0] == 403
    assert _req(hud, "GET", "/?token=wrong")[0] == 403
    status, raw = _req(hud, "GET", "/?token=" + TOKEN)
    assert status == 200 and b"JARVIS" in raw and TOKEN.encode() in raw


def test_chat_api_rules(server):
    hud, _ = server
    assert _req(hud, "POST", "/api/chat", {"text": "hi"})[0] == 401
    ok = {"X-Token": TOKEN}
    status, raw = _req(hud, "POST", "/api/chat", {"text": "hi"}, ok)
    assert status == 200 and json.loads(raw)["reply"] == "echo:hi"
    assert _req(hud, "POST", "/api/chat", {"text": "  "}, ok)[0] == 400
    assert _req(hud, "POST", "/api/chat", "not json", ok)[0] == 400
    status, raw = _req(hud, "POST", "/api/chat", {"text": "boom"}, ok)
    assert status == 500 and b"secret detail" not in raw


def test_wrong_host_header_is_refused(server):
    hud, _ = server
    status, _raw = _req(hud, "GET", "/?token=" + TOKEN, headers={"Host": "evil.example"})
    assert status == 403


def test_stop_button_calls_callback(server):
    hud, stopped = server
    assert _req(hud, "POST", "/api/stop", {}, {"X-Token": TOKEN})[0] == 200
    assert stopped == [1]


def test_only_localhost_allowed():
    with pytest.raises(ValueError):
        WebHUD(lambda t: "", host="0.0.0.0")