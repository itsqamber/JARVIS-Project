"""Power Mode: optional auto-approval for LOW and MEDIUM risk tools.

HIGH risk tools (and any unknown tool) always ask. The emergency stop switches
Power Mode off immediately. Use as:  ToolRegistry(audit, stop, confirm=power.confirm)
"""
from __future__ import annotations

import threading
from typing import Any, Callable

AUTO_RISKS = frozenset({"low", "medium"})


def _risk_text(risk: Any) -> str:
    return str(getattr(risk, "value", risk)).lower()


class PowerMode:
    def __init__(self, risk_of: Callable[[str], Any], ask: Callable[[str, dict[str, Any]], bool],
                 is_stopped: Callable[[], bool] | None = None) -> None:
        self._risk_of = risk_of
        self._ask = ask
        self._is_stopped = is_stopped or (lambda: False)
        self._enabled = threading.Event()

    @property
    def enabled(self) -> bool:
        return self._enabled.is_set()

    def enable(self) -> None:
        self._enabled.set()

    def disable(self) -> None:
        self._enabled.clear()

    def confirm(self, name: str, args: dict[str, Any]) -> bool:
        if self._is_stopped():
            self._enabled.clear()
            return False
        try:
            risk = _risk_text(self._risk_of(name))
        except Exception:
            risk = "high"  # unknown tool: treat as dangerous
        if self._enabled.is_set() and risk in AUTO_RISKS:
            return True
        return bool(self._ask(name, args))