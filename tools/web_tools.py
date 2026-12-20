"""Better web tools: current web results and fresh news through the free DuckDuckGo search (ddgs package)."""
from __future__ import annotations

from typing import Any

from security.permissions import Risk

MAX_WEB_RESULTS = 6
MAX_NEWS_RESULTS = 8
_TIME_LIMITS = {"d": "d", "w": "w", "m": "m", "day": "d", "week": "w", "month": "m"}


def _client() -> Any:
    try:
        from ddgs import DDGS
    except ImportError:  # old package name
        from duckduckgo_search import DDGS
    return DDGS()


def _clip(text: Any, limit: int = 280) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "..."


def web_search(query: str) -> str:
    q = str(query).strip()
    if not q:
        return "Give a search query."
    try:
        rows = list(_client().text(q, max_results=MAX_WEB_RESULTS))
    except Exception as exc:  # network, rate limit, package problems: tell the AI so it can adapt
        return f"Search failed ({type(exc).__name__}). Try different words or fewer words."
    if not rows:
        return "No results. Try different words, or English keywords."
    lines = []
    for number, row in enumerate(rows, 1):
        url = row.get("href") or row.get("url") or ""
        lines.append(f"{number}. {_clip(row.get('title'), 120)}\n   {url}\n   {_clip(row.get('body'))}")
    return "\n\n".join(lines)


def news_search(query: str, days: str = "w") -> str:
    q = str(query).strip()
    if not q:
        return "Give a news topic."
    limit = _TIME_LIMITS.get(str(days).strip().lower(), "w")
    try:
        client = _client()
        try:
            rows = list(client.news(q, max_results=MAX_NEWS_RESULTS, timelimit=limit))
        except TypeError:  # an older package without the timelimit option
            rows = list(client.news(q, max_results=MAX_NEWS_RESULTS))
    except Exception as exc:
        return f"News search failed ({type(exc).__name__}). Try web_search instead."
    if not rows:
        return "No news found. Try a broader topic, days='m', or web_search."
    lines = []
    for number, row in enumerate(rows, 1):
        source = row.get("source") or ""
        date = str(row.get("date") or "")[:10]
        lines.append(f"{number}. {_clip(row.get('title'), 140)} ({source}, {date})\n   {row.get('url') or ''}\n   {_clip(row.get('body'))}")
    return "\n\n".join(lines)


def register_web_tools(registry: Any) -> None:
    """Add web_search and news_search. Replaces an older web_search tool if one is registered."""
    tools_map = getattr(registry, "_tools", None)
    if isinstance(tools_map, dict):
        for name in ("web_search", "news_search"):
            tools_map.pop(name, None)
    registry.register("web_search", "Search the web for current information. args: query",
                      Risk.LOW, web_search)
    registry.register("news_search",
                      "Latest NEWS headlines on a topic. args: query, days ('d'=day, 'w'=week (default), 'm'=month)",
                      Risk.LOW, news_search)
