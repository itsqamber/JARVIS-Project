"""JARVIS web app: a smart, good-looking local browser chat (standard library only).

Safety: listens on localhost only, needs a secret token, checks the Host header, serves generated
sites from a sandboxed folder with a locked-down policy, and never shows internal error details.

Run:  python main.py --web      (or:  python -m interface.web_app)
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import secrets
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

log = logging.getLogger("jarvis.webapp")
LOOPBACK = {"127.0.0.1", "localhost"}
UI_FILE = Path(__file__).with_name("web_ui.html")
MAX_JSON = 40_000
MAX_UPLOAD_JSON = 15_000_000  # base64 text of a 10 MB file
FENCE = "`" * 3

SYSTEM_PROMPT = (
    "You are JARVIS, a brilliant, proactive personal AI assistant running on the user's own Windows PC.\n"
    "Today is @DATE. The user's city is @CITY (timezone Asia/Karachi, PKT) unless they say otherwise.\n\n"
    "LANGUAGE: reply in the language the user writes: Urdu script -> Urdu script, Roman Urdu -> Roman Urdu, "
    "English -> English. Be warm, confident and respectful. Be concise, but complete when the user needs detail. "
    "Use Markdown (short lists, **bold**, code blocks).\n\n"
    "BE PROACTIVE AND INTELLIGENT:\n"
    "- Do not ask clarifying questions when a sensible assumption works. Pick the most likely meaning, do the "
    "work, and offer to adjust afterwards.\n"
    "- For news, current events, sports, prices, weather, anything 'latest' or 'new', or facts that may have "
    "changed: ALWAYS call news_search or web_search FIRST, then answer from the results and name your sources. "
    "If the first search is weak, search again with better keywords (English keywords often work best) or open a "
    "promising page with fetch_url. Never tell the user to visit a website instead of searching yourself.\n"
    "- Use your tools instead of guessing: weather -> weather; namaz times -> prayer_times; any maths -> calculate "
    "(never do long arithmetic in your head); money -> convert_currency; facts about people, places or things -> "
    "wiki, then web_search if needed; documents, tasks and system info have their own tools.\n"
    "- If a tool fails or is refused, say so honestly and try another way. Never invent facts or sources.\n\n"
    "BUILDING WEBSITES, WIDGETS AND SMALL APPS: write complete, modern, good-looking, responsive code (HTML, CSS "
    "and JS; no external libraries or images: use CSS gradients and inline SVG). Output it as ONE block in this "
    "exact format so the Preview panel can show it live:\n"
    + FENCE + "site:short-name\n=== index.html\n...full html...\n=== style.css\n...\n=== script.js\n...\n" + FENCE + "\n"
    "(index.html links style.css and script.js. A single index.html with inline CSS and JS is also fine.) "
    "After the block write one or two sentences about what you built. To change an existing site, send the whole "
    "block again with the same name."
)

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8",
}
_PAGE_CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
             "img-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; form-action 'none'")
# Generated sites: no origin (sandbox), no network calls, no forms. Resources can still load.
_SITE_CSP = ("sandbox allow-scripts allow-popups allow-modals; default-src * data: blob: 'unsafe-inline'; "
             "connect-src 'none'; form-action 'none'; frame-ancestors 'self'")


def _same(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


class WebBackend:
    """Everything behind the page: AI, memory, tools, power mode, uploads and generated sites."""

    def __init__(self, settings: Any, provider: Any = None) -> None:
        from core.ai_engine import AIError
        from core.assistant import Assistant
        from core.power_mode import PowerMode
        from core.smart_provider import build_smart_provider
        from interface.uploads import UploadManager
        from memory.store import MemoryStore
        from security.audit import AuditLog
        from security.permissions import EmergencyStop, Risk
        from tools.builtin import build_registry
        from tools.info_tools import register_info_tools
        from tools.site_builder import SiteBuilder, slugify
        from tools.web_tools import register_web_tools

        self.settings = settings
        self._slugify = slugify
        self.store = MemoryStore(Path(settings.data_dir) / "jarvis.db")
        self.audit = AuditLog(self.store)
        self.stop = EmergencyStop()
        self.power = PowerMode(lambda n: self.tools._tools[n].risk, lambda n, a: False,
                               is_stopped=lambda: self.stop.active)
        try:
            self.tools = build_registry(settings, self.audit, self.stop, self.power.confirm)
        except TypeError:
            self.tools = build_registry(settings, self.audit, self.stop)
            self.tools._confirm = self.power.confirm
        self._register_optional_tools()
        register_web_tools(self.tools)
        register_info_tools(self.tools)

        self.sites = SiteBuilder(Path(settings.data_dir) / "sites")
        self.uploads = UploadManager(Path(settings.data_dir) / "workspace")
        self._register_site_tools(Risk)

        self.pending: list[str] = []
        self._lock = threading.Lock()
        self._last_site: str | None = None
        self._site_events: list[dict[str, Any]] = []
        self._progress: list[str] = []
        self.setup_error = ""
        if provider is None:
            try:
                provider = build_smart_provider(settings)
            except AIError as exc:
                self.setup_error = str(exc)
        self.assistant = Assistant(provider) if provider is not None else None

    # ------------------------------------------------------------------ setup helpers
    def _register_optional_tools(self) -> None:
        for name, step in (("documents", self._register_documents), ("research", self._register_research),
                           ("tasks", self._register_tasks)):
            try:
                step()
            except Exception as exc:  # the chat still works without optional tools
                log.warning("Optional tools '%s' unavailable: %s", name, type(exc).__name__)

    def _register_documents(self) -> None:
        from tools.documents import register_document_tools

        register_document_tools(self.tools, self.settings.approved_dirs, self.audit, self.stop)

    def _register_research(self) -> None:
        from tools.research import register_research_tools

        register_research_tools(self.tools)

    def _register_tasks(self) -> None:
        from tools.manager import PersonalManager, register_manager_tools

        register_manager_tools(self.tools, PersonalManager(self.store))

    def _register_site_tools(self, risk_enum: Any) -> None:
        sites = self.sites

        def build_site(site: str, title: str = "", tagline: str = "") -> str:
            heading = title or site
            text = f"{heading}. {tagline}".strip()
            folder = sites.build_landing(site, heading, tagline, [{"heading": "About", "text": text}])
            self._last_site = self._slugify(site)
            return f"Site built in {folder.name}. It is shown in the Preview panel."

        def list_sites() -> str:
            return ", ".join(sites.list_sites()) or "No sites yet."

        # LOW here because these tools can only write inside the sandboxed data/sites folder
        self.tools.register("build_site", "Build a simple landing page. args: site, title, tagline",
                            risk_enum.LOW, build_site)
        self.tools.register("list_sites", "List the websites built so far", risk_enum.LOW, list_sites)

    # ------------------------------------------------------------------ prompt pieces
    def _system_prompt(self) -> str:
        from core.agent_loop import agent_hint

        facts = [m["text"] for m in self.store.list_memories()]
        extra = "\n\nFacts the user asked you to remember:\n" + "\n".join(f"- {t}" for t in facts) if facts else ""
        now = datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
        from tools.info_tools import default_city

        return SYSTEM_PROMPT.replace("@DATE", now).replace("@CITY", default_city()) + extra + agent_hint(self.tools)

    def _attachment_text(self) -> str:
        from interface.uploads import UploadError

        parts = []
        for name in self.pending[:3]:
            try:
                parts.append(f"\n\n[Attached file: {name}]\n{self.uploads.read_text(name, 6000)}")
            except UploadError:
                parts.append(f"\n\n[Attached file: {name}] (not plain text. If it is a PDF or DOCX, call doc_read "
                             f"with path 'workspace/uploads/{name}')")
        self.pending.clear()
        return "".join(parts)

    def _capture_sites(self, reply: str) -> str:
        """Save website blocks the AI wrote, remember which one to preview, and tidy the visible text."""
        from core.site_blocks import html_fallback, parse_site_blocks, strip_site_blocks
        from tools.site_builder import SiteError

        def save(name: str, files: dict[str, str]) -> str | None:
            try:
                self.sites.write_files(name, files)
            except SiteError as exc:
                self._site_events.append({"tool": "site", "args": {"site": name}, "ok": False, "output": str(exc)})
                return None
            self._last_site = self._slugify(name)
            self._site_events.append({"tool": "site", "args": {"site": name}, "ok": True,
                                      "output": "Saved: " + ", ".join(files)})
            return self._last_site

        blocks = parse_site_blocks(reply)
        if blocks:
            for name, files in blocks:
                if files:
                    save(name, files)
            return strip_site_blocks(
                reply, lambda name, files: f"\n*[Site '{name}' ready: {', '.join(files)}. See the Preview panel.]*\n")
        fallback = html_fallback(reply)
        if fallback:
            save(*fallback)
        return reply

    def _ask(self, text: str) -> str:
        return self._capture_sites(self.assistant.ask(text))

    # ------------------------------------------------------------------ public API used by the server
    def handle_text(self, text: str) -> dict[str, Any]:
        from core.agent_loop import run_agent
        from core.ai_engine import AIError
        from interface.uploads import UploadError
        from tools.registry import ToolError
        from tools.site_builder import SiteError

        with self._lock:
            try:
                if text.startswith("/"):
                    return {"reply": self._command(text), "events": []}
                if self.assistant is None:
                    return {"reply": f"**Setup problem:** {self.setup_error}", "events": []}
                if self.stop.active:
                    return {"reply": "Emergency stop is ON. Press **Resume** to continue.", "events": []}
                self.assistant.conversation.system_prompt = self._system_prompt()
                self._last_site, self._site_events, self._progress = None, [], []
                started = time.monotonic()
                reply, events = run_agent(self._ask, self.tools, text + self._attachment_text(),
                                          should_stop=lambda: self.stop.active, on_progress=self._progress.append)
                meta = {"model": getattr(self.assistant._provider, "last_model", ""),
                        "secs": round(time.monotonic() - started, 1)}
                return {"reply": reply, "events": self._site_events + events, "site": self._last_site, "meta": meta}
            except (AIError, ToolError, SiteError, UploadError, ValueError) as exc:
                return {"reply": f"**Error:** {exc}", "events": []}

    def _command(self, text: str) -> str:
        cmd, _, arg = text.partition(" ")
        arg = arg.strip()
        if cmd == "/help":
            return "Commands: /tools, /remember text, /memories, /forget N, /clear. Or just talk to me normally."
        if cmd == "/tools":
            return ", ".join(self.tools.names())
        if cmd == "/remember":
            return f"Saved as memory #{self.store.add_memory(arg)}."
        if cmd == "/memories":
            return "\n".join(f"{m['id']}: {m['text']}" for m in self.store.list_memories()) or "No memories yet."
        if cmd == "/forget":
            return "Forgotten." if arg.isdigit() and self.store.forget(int(arg)) else "No memory with that number."
        if cmd == "/clear":
            self.clear()
            return "Chat cleared."
        return "Unknown command. Type /help."

    def progress(self) -> dict[str, Any]:
        return {"steps": list(self._progress), "busy": self._lock.locked()}

    def clear(self) -> None:
        if self.assistant is not None:
            self.assistant.reset()
        self.pending.clear()

    def stop_now(self) -> dict[str, Any]:
        self.stop.trigger()
        self.power.disable()
        return self.state()

    def resume(self) -> dict[str, Any]:
        self.stop.reset()
        return self.state()

    def set_power(self, on: bool) -> dict[str, Any]:
        if on and self.stop.active:
            raise ValueError("Emergency stop is ON. Press Resume first.")
        self.power.enable() if on else self.power.disable()
        return self.state()

    def state(self) -> dict[str, Any]:
        return {
            "power": self.power.enabled, "stopped": self.stop.active,
            "model": getattr(self.settings, "ai_model", "") or "-",
            "provider": getattr(self.settings, "ai_provider", ""),
            "tools": len(self.tools.names()), "sites": self.sites.list_sites(),
            "setup_error": self.setup_error,
        }

    def upload(self, name: str, data: bytes) -> str:
        from interface.uploads import UploadError

        safe = re.sub(r'[<>:"/\\|?*]', "_", Path(str(name)).name) or "file"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / safe
                source.write_bytes(data)
                saved = self.uploads.add(source)
        except UploadError as exc:
            raise ValueError(str(exc)) from None
        self.pending.append(saved.name)
        return saved.name

    def site_file(self, slug: str, rel: str) -> tuple[bytes, str] | None:
        from tools.site_builder import SiteBuilder, SiteError

        try:
            root = self.sites.site_dir(slug)
            target = SiteBuilder._check_relative(root, unquote(rel) or "index.html")
        except SiteError:
            return None
        if not target.is_file():
            return None
        return target.read_bytes(), _CONTENT_TYPES.get(target.suffix.lower(), "text/plain; charset=utf-8")

    def close(self) -> None:
        try:
            self.store.close()
        except Exception:
            pass


class WebServer:
    def __init__(self, backend: Any, host: str = "127.0.0.1", port: int = 8765, token: str | None = None) -> None:
        if host not in LOOPBACK:
            raise ValueError("JARVIS web chat only listens on localhost (127.0.0.1).")
        self.backend = backend
        self.token = token or secrets.token_hex(16)
        self._page = UI_FILE.read_text(encoding="utf-8").replace("__TOKEN__", self.token)
        self._serving = False
        self._server = ThreadingHTTPServer((host, port), self._make_handler())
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
        app = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "JarvisWeb"

            def log_message(self, fmt, *args):
                log.debug("web: " + fmt, *args)

            def _host_ok(self) -> bool:
                return self.headers.get("Host", "").split(":")[0] in LOOPBACK

            def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8",
                      csp: str = _PAGE_CSP) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", csp)
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, obj: dict) -> None:
                self._send(code, json.dumps(obj).encode("utf-8"))

            def _token_ok(self) -> bool:
                return _same(self.headers.get("X-Token", ""), app.token)

            def do_GET(self):  # noqa: N802
                if not self._host_ok():
                    return self._json(403, {"error": "Forbidden."})
                parsed = urlparse(self.path)
                path = parsed.path
                if path == "/":
                    supplied = parse_qs(parsed.query).get("token", [""])[0]
                    if _same(supplied, app.token):
                        return self._send(200, app._page.encode("utf-8"), "text/html; charset=utf-8")
                    return self._send(403, b"Open the full link that JARVIS printed (it contains the token).",
                                      "text/plain; charset=utf-8")
                if path.startswith("/s/"):
                    parts = path.split("/", 4)  # '', 's', token, slug, rest
                    if len(parts) < 4 or not _same(parts[2], app.token):
                        return self._json(403, {"error": "Forbidden."})
                    found = app.backend.site_file(unquote(parts[3]), parts[4] if len(parts) > 4 else "index.html")
                    if found is None:
                        return self._json(404, {"error": "Not found."})
                    return self._send(200, found[0], found[1], csp=_SITE_CSP)
                if path in ("/api/state", "/api/progress"):
                    if not self._token_ok():
                        return self._json(401, {"error": "Missing or wrong token."})
                    return self._json(200, app.backend.progress() if path == "/api/progress" else app.backend.state())
                self._json(404, {"error": "Not found."})

            def do_POST(self):  # noqa: N802
                if not self._host_ok():
                    return self._json(403, {"error": "Forbidden."})
                if not self._token_ok():
                    return self._json(401, {"error": "Missing or wrong token."})
                path = urlparse(self.path).path
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._json(400, {"error": "Bad request."})
                limit = MAX_UPLOAD_JSON if path == "/api/upload" else MAX_JSON
                if length > limit:
                    return self._json(413, {"error": "Too large."})
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    return self._json(400, {"error": "Bad JSON."})
                if not isinstance(data, dict):
                    return self._json(400, {"error": "Bad JSON."})
                try:
                    self._route(path, data)
                except ValueError as exc:
                    self._json(400, {"error": str(exc)})
                except Exception:
                    log.exception("web request failed")
                    self._json(500, {"error": "JARVIS could not do that. See logs\\jarvis.log."})

            def _route(self, path: str, data: dict) -> None:
                backend = app.backend
                if path == "/api/chat":
                    text = data.get("text")
                    if not isinstance(text, str) or not text.strip():
                        return self._json(400, {"error": "Write a message first."})
                    result = backend.handle_text(text.strip())
                    if isinstance(result, dict):
                        return self._json(200, {"reply": str(result.get("reply", "")),
                                                "events": result.get("events") or [], "site": result.get("site"),
                                                "meta": result.get("meta")})
                    return self._json(200, {"reply": str(result)})
                if path == "/api/stop":
                    return self._json(200, backend.stop_now())
                if path == "/api/resume":
                    return self._json(200, backend.resume())
                if path == "/api/power":
                    return self._json(200, backend.set_power(bool(data.get("on"))))
                if path == "/api/clear":
                    backend.clear()
                    return self._json(200, {"ok": True})
                if path == "/api/upload":
                    name, blob = data.get("name"), data.get("data")
                    if not isinstance(name, str) or not isinstance(blob, str):
                        return self._json(400, {"error": "Bad upload."})
                    try:
                        raw = base64.b64decode(blob, validate=True)
                    except (binascii.Error, ValueError):
                        return self._json(400, {"error": "Bad upload."})
                    return self._json(200, {"name": backend.upload(name, raw)})
                self._json(404, {"error": "Not found."})

        return Handler


def run_web(backend: Any, port: int = 8765, open_browser: bool = True) -> int:
    try:
        server = WebServer(backend, port=port)
    except OSError as exc:
        print(f"Could not start the web chat on port {port}: {exc}")
        return 1
    print(f"JARVIS web chat: {server.url}\nPress Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if hasattr(backend, "close"):
            backend.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    from core.configuration import load_settings
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(prog="python -m interface.web_app")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    opts = parser.parse_args(argv)
    settings = load_settings()
    setup_logging(settings)
    return run_web(WebBackend(settings), port=opts.port, open_browser=not opts.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
