"""Local browser chat for JARVIS (standard library only).

Safety: listens on localhost only, needs a secret token, checks the Host header
(protects against DNS rebinding) and never shows internal error details.
Requests are handled one at a time on the thread that calls serve_forever(), so
create SQLite objects on that same (main) thread.

Run:  python -m interface.web_hud
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

log = logging.getLogger("jarvis.web")
LOOPBACK = {"127.0.0.1", "localhost"}
MAX_BODY = 20_000

_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JARVIS</title>
<style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0b1220;color:#e6f1ff;display:flex;flex-direction:column;height:100vh}
h1{margin:0;padding:14px 18px;color:#00d4ff;border-bottom:1px solid #1c2b4a}
#log{flex:1;overflow-y:auto;padding:16px 18px}
.you{color:#9ad9ff;margin:8px 0;white-space:pre-wrap}.bot{margin:8px 0;white-space:pre-wrap}
.row{display:flex;gap:8px;padding:12px 18px;border-top:1px solid #1c2b4a}
textarea{flex:1;background:#121c33;color:#e6f1ff;border:1px solid #1c2b4a;border-radius:8px;padding:10px;font-size:1rem}
button{background:#00d4ff;color:#04121f;border:0;border-radius:8px;padding:0 18px;font-weight:600;cursor:pointer}
button:disabled{opacity:.5}button.stop{background:#ff4d4d;color:#fff}
</style></head><body>
<h1>JARVIS</h1><div id="log"></div>
<div class="row"><textarea id="box" rows="2" placeholder="Type a message or a command like /tools"></textarea>
<button id="send">Send</button><button id="stop" class="stop">STOP</button></div>
<script>
const T = "@TOKEN";
const log = document.getElementById("log"), box = document.getElementById("box");
const sendBtn = document.getElementById("send"), stopBtn = document.getElementById("stop");
function add(cls, text) {
  const d = document.createElement("div"); d.className = cls;
  d.textContent = (cls === "you" ? "You: " : "JARVIS: ") + text;
  log.appendChild(d); log.scrollTop = log.scrollHeight;
}
async function call(path, payload) {
  const r = await fetch(path, {method: "POST",
    headers: {"Content-Type": "application/json", "X-Token": T}, body: JSON.stringify(payload || {})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}
async function send() {
  const t = box.value.trim(); if (!t) return;
  box.value = ""; add("you", t); sendBtn.disabled = true;
  try { add("bot", (await call("/api/chat", {text: t})).reply); }
  catch (e) { add("bot", "[Error] " + e.message); }
  sendBtn.disabled = false; box.focus();
}
sendBtn.onclick = send;
box.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
stopBtn.onclick = async () => {
  try { await call("/api/stop"); add("bot", "Emergency stop ON. Type /resume to allow tools again."); }
  catch (e) { add("bot", "[Error] " + e.message); }
};
</script></body></html>
"""


def _same(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


class WebHUD:
    def __init__(self, handle_text: Callable[[str], str], on_stop: Callable[[], None] | None = None,
                 host: str = "127.0.0.1", port: int = 8765, token: str | None = None) -> None:
        if host not in LOOPBACK:
            raise ValueError("JARVIS web chat only listens on localhost (127.0.0.1).")
        self.handle_text = handle_text
        self.on_stop = on_stop or (lambda: None)
        self.token = token or secrets.token_hex(16)
        self._serving = False
        self._server = HTTPServer((host, port), self._make_handler())
        self.host = host
        self.port = self._server.server_address[1]

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?token={self.token}"

    def serve_forever(self) -> None:
        self._serving = True
        try:
            self._server.serve_forever()
        finally:
            self._serving = False

    def close(self) -> None:
        if self._serving:
            self._server.shutdown()
        self._server.server_close()

    def _make_handler(self):
        hud = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "JarvisWeb"

            def log_message(self, fmt, *args):
                log.debug("web: " + fmt, *args)

            def _host_ok(self) -> bool:
                return self.headers.get("Host", "").split(":")[0] in LOOPBACK

            def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy",
                                 "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, obj: dict) -> None:
                self._send(code, json.dumps(obj).encode("utf-8"))

            def do_GET(self):
                if not self._host_ok():
                    return self._json(403, {"error": "Forbidden."})
                parsed = urlparse(self.path)
                supplied = parse_qs(parsed.query).get("token", [""])[0]
                if parsed.path == "/" and _same(supplied, hud.token):
                    page = _PAGE.replace("@TOKEN", hud.token)
                    return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
                if parsed.path == "/":
                    return self._send(403, b"Open the full link that JARVIS printed (it contains the token).",
                                      "text/plain; charset=utf-8")
                self._json(404, {"error": "Not found."})

            def do_POST(self):
                if not self._host_ok():
                    return self._json(403, {"error": "Forbidden."})
                if not _same(self.headers.get("X-Token", ""), hud.token):
                    return self._json(401, {"error": "Missing or wrong token."})
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._json(400, {"error": "Bad request."})
                if length > MAX_BODY:
                    return self._json(413, {"error": "Message too long."})
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    return self._json(400, {"error": "Bad JSON."})
                if not isinstance(data, dict):
                    return self._json(400, {"error": "Bad JSON."})
                path = urlparse(self.path).path
                if path == "/api/stop":
                    hud.on_stop()
                    return self._json(200, {"ok": True})
                if path == "/api/chat":
                    text = data.get("text")
                    if not isinstance(text, str) or not text.strip():
                        return self._json(400, {"error": "Write a message first."})
                    try:
                        reply = hud.handle_text(text.strip())
                    except Exception:
                        log.exception("web chat handler failed")
                        return self._json(500, {"error": "JARVIS could not answer. See logs\\jarvis.log."})
                    return self._json(200, {"reply": str(reply)})
                self._json(404, {"error": "Not found."})

        return Handler


def run_web(handle_text: Callable[[str], str], on_stop: Callable[[], None] | None = None,
            port: int = 8765, open_browser: bool = True) -> int:
    try:
        hud = WebHUD(handle_text, on_stop, port=port)
    except OSError as exc:
        print(f"Could not start web chat on port {port}: {exc}")
        return 1
    print(f"JARVIS web chat: {hud.url}\nPress Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(hud.url)
    try:
        hud.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hud.close()
    return 0


def build_default_handler(settings):
    """A working chat + slash-command handler built from the Phase 1-4 modules.

    Risky tools (like /open) are denied here because a web page cannot ask a
    yes/no question safely; use the terminal or the HUD for those.
    """
    from core.ai_engine import AIError, create_provider
    from core.assistant import Assistant
    from memory.store import MemoryStore
    from security.audit import AuditLog
    from security.permissions import EmergencyStop
    from tools.builtin import build_registry
    from core.tool_loop import run_with_tools, tools_hint
    from tools.registry import ToolError
    from tools.site_builder import SiteBuilder, SiteError

    store = MemoryStore(settings.data_dir / "jarvis.db")
    stop = EmergencyStop()
    audit = AuditLog(store)
    tools = build_registry(settings, audit, stop)
    try:
        from tools.documents import register_document_tools
        from tools.manager import PersonalManager, register_manager_tools
        from tools.research import register_research_tools

        register_document_tools(tools, settings.approved_dirs, audit, stop)
        register_research_tools(tools)
        register_manager_tools(tools, PersonalManager(store))
    except Exception as exc:  # optional tools: the chat still works without them
        log.warning("Some optional tools are unavailable: %s", type(exc).__name__)
    sites = SiteBuilder(settings.data_dir / "sites")
    try:
        assistant = Assistant(create_provider(settings))
        setup_error = ""
    except AIError as exc:
        assistant, setup_error = None, str(exc)
    base_prompt = assistant.conversation.system_prompt if assistant else ""

    def dispatch(text: str) -> str:
        cmd, _, arg = text.partition(" ")
        arg = arg.strip()
        if cmd == "/stop":
            stop.trigger()
            return "Emergency stop ON. Type /resume to allow tools again."
        if cmd == "/resume":
            stop.reset()
            return "Emergency stop OFF."
        if cmd == "/tools":
            return ", ".join(tools.names())
        if cmd == "/tool":
            tool_name, _, raw = arg.partition(" ")
            try:
                kwargs = json.loads(raw) if raw.strip() else {}
            except ValueError:
                return "[Error] Arguments must be JSON, for example: /tool list_sites {}"
            if not isinstance(kwargs, dict):
                return "[Error] Arguments must be a JSON object."
            return tools.run(tool_name, **kwargs)
        if cmd == "/time":
            return tools.run("current_time")
        if cmd == "/sysinfo":
            return tools.run("system_info")
        if cmd == "/find":
            return tools.run("find_files", pattern=arg)
        if cmd == "/remember":
            return f"Saved as memory #{store.add_memory(arg)}."
        if cmd == "/memories":
            return "\n".join(f"{m['id']}: {m['text']}" for m in store.list_memories()) or "No memories yet."
        if cmd == "/sites":
            return "\n".join(sites.list_sites()) or "No sites yet."
        if cmd in ("/site", "/preview"):
            if stop.active:
                return "Emergency stop is active. Type /resume first."
            if cmd == "/preview":
                return sites.preview(arg)
            parts = [p.strip() for p in arg.split("|")]
            name = parts[0]
            title = parts[1] if len(parts) > 1 and parts[1] else name
            tagline = parts[2] if len(parts) > 2 else ""
            folder = sites.build_landing(name, title, tagline,
                                         [{"heading": "About", "text": f"{title}. {tagline}".strip()}])
            return f"Built {folder}. Type /preview {name} to open it."
        if text.startswith("/"):
            return ("Unknown command. Try /tools /time /sysinfo /find /remember /memories "
                    "/site name | title | tagline /sites /preview /stop /resume")
        if assistant is None:
            return f"[Setup problem] {setup_error}"
        facts = [m["text"] for m in store.list_memories()]
        extra = "\nFacts the user asked you to remember:\n" + "\n".join(f"- {t}" for t in facts) if facts else ""
        assistant.conversation.system_prompt = base_prompt + extra + tools_hint(tools, low_only=True)
        return run_with_tools(assistant.ask, tools, text)

    def handle(text: str) -> str:
        try:
            return dispatch(text)
        except (ToolError, SiteError, AIError, ValueError, TypeError) as exc:
            return f"[Error] {exc}"

    return handle, stop.trigger


def main(argv: list[str] | None = None) -> int:
    import argparse

    from core.configuration import load_settings
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(prog="python -m interface.web_hud")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    opts = parser.parse_args(argv)
    settings = load_settings()
    setup_logging(settings)
    handle, on_stop = build_default_handler(settings)
    return run_web(handle, on_stop, port=opts.port, open_browser=not opts.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())