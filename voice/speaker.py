"""Offline Text-to-Speech using Windows built-in voices via pyttsx3."""
from __future__ import annotations

import logging

log = logging.getLogger("jarvis.voice")


class Speaker:
    """Thin wrapper around pyttsx3 so JARVIS can speak without blocking or crashing."""

    def __init__(self, rate: int = 175, volume: float = 0.9) -> None:
        self._rate = rate
        self._volume = max(0.0, min(1.0, volume))
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, state: bool) -> None:
        self._enabled = bool(state)

    def speak(self, text: str) -> bool:
        """Speak text aloud. Returns True if spoken, False if skipped or unavailable."""
        cleaned = (text or "").strip()
        if not self._enabled or not cleaned:
            return False

        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self._rate)
            engine.setProperty("volume", self._volume)
            engine.say(cleaned)
            engine.runAndWait()
            engine.stop()
            return True
        except Exception as exc:
            log.warning("TTS unavailable (%s): %s", type(exc).__name__, exc)
            return False