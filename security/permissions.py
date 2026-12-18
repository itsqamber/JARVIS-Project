"""Risk levels and the emergency stop switch."""
from __future__ import annotations

import threading
from enum import Enum


class Risk(Enum):
    LOW = "low"        # runs by itself (e.g. read the time)
    MEDIUM = "medium"  # asks the user first (e.g. open an app)
    HIGH = "high"      # asks the user first (e.g. delete or change files)


class EmergencyStop:
    """When active, no tool may run until reset() is called."""

    def __init__(self) -> None:
        self._event = threading.Event()

    @property
    def active(self) -> bool:
        return self._event.is_set()

    def trigger(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()