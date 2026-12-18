"""Multi-agent router, specialized prompts, and context-aware prompt builder."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True)
class AgentProfile:
    name: str
    system_prompt: str
    allowed_tools: tuple[str, ...]
    keywords: tuple[str, ...]


AGENTS: dict[str, AgentProfile] = {
    "coding": AgentProfile(
        name="coding",
        system_prompt=(
            "You are JARVIS Coding Agent. Write clean, minimal, Python 3.13-compatible code, "
            "explain edge cases briefly, and avoid unnecessary rewrites."
        ),
        allowed_tools=("doc_read", "doc_write", "doc_search", "system_info"),
        keywords=("code", "python", "bug", "error", "traceback", "pytest", "function", "refactor", "git"),
    ),
    "research": AgentProfile(
        name="research",
        system_prompt=(
            "You are JARVIS Research Agent. Give structured, verified summaries, "
            "separate facts from assumptions, and cite sources when available."
        ),
        allowed_tools=("web_search", "fetch_url", "doc_search", "doc_read"),
        keywords=("research", "search", "compare", "sources", "latest", "docs", "summarize", "article"),
    ),
    "writing": AgentProfile(
        name="writing",
        system_prompt=(
            "You are JARVIS Writing Agent. Draft clear, natural copy in English or Roman Urdu "
            "matching the user's tone, with concise structure."
        ),
        allowed_tools=("clipboard_read", "clipboard_write", "clipboard_prepare", "doc_write"),
        keywords=("draft", "email", "write", "translate", "rewrite", "pitch", "proposal", "copy"),
    ),
    "automation": AgentProfile(
        name="automation",
        system_prompt=(
            "You are JARVIS Automation Agent. Prioritize safety, confirmation prompts, "
            "and approved-folder boundaries before executing tasks."
        ),
        allowed_tools=("current_time", "system_info", "find_files", "open_app", "task_add", "task_list", "task_due_soon"),
        keywords=("open", "launch", "schedule", "reminder", "task", "deadline", "clipboard", "files"),
    ),
    "general": AgentProfile(
        name="general",
        system_prompt=(
            "You are JARVIS, a helpful, concise personal AI assistant."
        ),
        allowed_tools=("current_time", "system_info", "task_list"),
        keywords=(),
    ),
}


class AgentRouter:
    """Route user requests to the best-matching specialized agent."""

    def __init__(self, profiles: dict[str, AgentProfile] | None = None) -> None:
        self._profiles = profiles or AGENTS

    def route(self, text: str, preferred_agent: str | None = None) -> AgentProfile:
        if preferred_agent:
            key = preferred_agent.strip().lower()
            if key in self._profiles:
                return self._profiles[key]

        lowered = (text or "").lower()
        best_name = "general"
        best_score = 0

        for name, profile in self._profiles.items():
            if name == "general":
                continue
            score = sum(1 for kw in profile.keywords if kw in lowered)
            if score > best_score:
                best_score = score
                best_name = name

        return self._profiles[best_name]


def build_contextual_prompt(
    base_prompt: str,
    agent: AgentProfile,
    memories: Iterable[str] = (),
    open_tasks: Iterable[str] = (),
    recent_turns: Sequence[tuple[str, str]] = (),
    max_turns: int = 4,
) -> str:
    """Assemble a concise context-aware system prompt without blowing token limits."""
    parts = [base_prompt.strip(), agent.system_prompt.strip()]

    mem_list = [m.strip() for m in memories if m and m.strip()]
    if mem_list:
        parts.append("Approved memories:\n" + "\n".join(f"- {m}" for m in mem_list[:20]))

    task_list = [t.strip() for t in open_tasks if t and t.strip()]
    if task_list:
        parts.append("Active tasks/deadlines:\n" + "\n".join(f"- {t}" for t in task_list[:15]))

    if recent_turns:
        trimmed = recent_turns[-max_turns:]
        formatted = "\n".join(f"{role}: {msg[:240]}" for role, msg in trimmed)
        parts.append(f"Recent context:\n{formatted}")

    return "\n\n".join(p for p in parts if p)