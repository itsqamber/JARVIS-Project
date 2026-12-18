"""Safe research helper: lightweight web search and clean page text extraction."""
from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

from tools.registry import ToolError, ToolRegistry
from security.permissions import Risk

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


def web_search(query: str, max_results: int = 5) -> list[SearchResult]:
    cleaned = (query or "").strip()
    if not cleaned:
        raise ToolError("Research query cannot be empty.")

    try:
        from duckduckgo_search import DDGS  # type: ignore[import-not-found]
    except Exception as exc:
        raise ToolError("Web search requires 'duckduckgo-search' to be installed.") from exc

    results: list[SearchResult] = []
    try:
        with DDGS() as ddgs:
            for item in ddgs.text(cleaned, max_results=max_results):
                results.append(
                    SearchResult(
                        title=str(item.get("title", "")).strip(),
                        url=str(item.get("href", "")).strip(),
                        snippet=str(item.get("body", "")).strip(),
                    )
                )
    except Exception as exc:
        raise ToolError(f"Web search failed: {type(exc).__name__}") from exc
    return results


def fetch_page_summary(url: str, max_chars: int = 4000, timeout: float = 8.0) -> str:
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ToolError("Only http/https URLs are allowed.")

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "JARVIS-ResearchBot/0.7 (+local-assistant)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(250_000).decode("utf-8", errors="replace")
    except Exception as exc:
        raise ToolError(f"Could not fetch URL: {type(exc).__name__}") from exc

    text = _SPACE_RE.sub(" ", _TAG_RE.sub(" ", raw)).strip()
    if len(text) > max_chars:
        text = text[:max_chars] + "..."
    return text


def format_research_brief(query: str, results: list[SearchResult]) -> str:
    if not results:
        return f"Research brief for '{query}': no results found."
    lines = [f"Research brief for '{query}':"]
    for idx, r in enumerate(results, start=1):
        lines.append(f"{idx}. {r.title} ({r.url})\n   {r.snippet}")
    return "\n".join(lines)


def register_research_tools(registry: ToolRegistry) -> None:
    def _web_search_tool(query: str) -> str:
        return format_research_brief(query, web_search(query))

    def _fetch_url_tool(url: str) -> str:
        return fetch_page_summary(url)

    registry.register("web_search", "Search the web for research topics.", Risk.LOW, _web_search_tool)
    registry.register("fetch_url", "Fetch readable text from a public URL.", Risk.LOW, _fetch_url_tool)