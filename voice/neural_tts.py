"""Natural neural text-to-speech (free, online) with a safe fallback.

Uses Microsoft Edge's online voices through the `edge-tts` package (no API key).
Only the short spoken line is sent to Microsoft's service to become audio.
If the service is unreachable or the package is missing, JARVIS keeps working:
it uses the optional `fallback` voice (for example your pyttsx3 speaker).

Quick manual test on Windows:  python -m voice.neural_tts
"""
from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import re
import sys
import tempfile
import threading
import uuid
from typing import Callable

log = logging.getLogger("jarvis.voice")

URDU_VOICE = "ur-PK-AsadNeural"      # male; female alternative: ur-PK-UzmaNeural
ENGLISH_VOICE = "en-US-GuyNeural"

# Added to the system prompt while Voice is ON, so the AI also writes a line in
# Urdu script. Urdu voices read Urdu script well, but read Roman Urdu badly.
SPEECH_PROMPT_SUFFIX = (
    "\n\nVOICE MODE: If you reply in Roman Urdu, add one final line that starts with "
    "'URDU:' followed by the same reply shortened to at most 2 sentences, written in "
    "Urdu script (not Roman Urdu). If you reply in English, do not add that line."
)

_URDU_LINE = re.compile(r"^[ \t]*URDU[ \t]*:[ \t]*(.+?)[ \t]*$", re.IGNORECASE | re.MULTILINE)
_URDU_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F]")
_URL = re.compile(r"https?://\S+")
_MARKDOWN = re.compile(r"[*_`#>~|]+")


def split_reply(reply: str) -> tuple[str, str]:
    """Return (text_to_show, text_to_speak). The 'URDU:' line is hidden from the screen."""
    matches = list(_URDU_LINE.finditer(reply))
    if not matches:
        text = reply.strip()
        return text, text
    last = matches[-1]
    spoken = last.group(1).strip()
    shown = (reply[: last.start()] + reply[last.end():]).strip()
    return (shown or spoken), spoken


def clean_for_speech(text: str, max_chars: int = 600) -> str:
    """Remove links and markdown symbols and keep the spoken part reasonably short."""
    text = _MARKDOWN.sub("", _URL.sub("", text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        cut = text[:max_chars]
        end = max(cut.rfind(c) for c in ".!?\u06d4\u061f")
        text = cut[: end + 1] if end > 100 else cut
    return text


def has_urdu_script(text: str) -> bool:
    return bool(_URDU_SCRIPT.search(text))


def pick_voice(text: str, urdu_voice: str = URDU_VOICE, english_voice: str = ENGLISH_VOICE) -> str:
    return urdu_voice if has_urdu_script(text) else english_voice


def _edge_synth(text: str, voice: str, rate: str, volume: str, out_path: str) -> None:
    """Turn text into an MP3 file with edge-tts (needs internet)."""
    import edge_tts  # imported here so JARVIS still starts if it is not installed

    async def run() -> None:
        await asyncio.wait_for(
            edge_tts.Communicate(text, voice, rate=rate, volume=volume).save(out_path),
            timeout=25,
        )

    asyncio.run(run())


class WindowsMp3Player:
    """Plays an MP3 with the built-in Windows MCI. No extra library needed."""

    def __init__(self) -> None:
        self._alias: str | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _mci(command: str) -> int:
        if sys.platform != "win32":
            return 1
        return int(ctypes.windll.winmm.mciSendStringW(command, None, 0, None))

    def play(self, path: str) -> bool:
        alias = f"jarvis{uuid.uuid4().hex[:8]}"
        with self._lock:
            self._alias = alias
        try:
            if self._mci(f'open "{path}" type mpegvideo alias {alias}') != 0:
                return False
            return self._mci(f"play {alias} wait") == 0
        finally:
            self._mci(f"close {alias}")
            with self._lock:
                if self._alias == alias:
                    self._alias = None

    def stop(self) -> None:
        with self._lock:
            alias = self._alias
        if alias:
            self._mci(f"stop {alias}")


class NeuralSpeaker:
    """Non-blocking speaker. speak() returns at once; check is_speaking from your UI timer."""

    def __init__(
        self,
        urdu_voice: str = URDU_VOICE,
        english_voice: str = ENGLISH_VOICE,
        rate: str = "+0%",
        volume: str = "+0%",
        fallback: Callable[[str], None] | None = None,
        fallback_for_urdu: bool = False,
        synth: Callable[[str, str, str, str, str], None] = _edge_synth,
        player=None,
    ) -> None:
        self._urdu = urdu_voice
        self._english = english_voice
        self._rate = rate
        self._volume = volume
        self._fallback = fallback
        self._fallback_for_urdu = fallback_for_urdu  # local voices usually cannot read Urdu script
        self._synth = synth
        self._player = player or WindowsMp3Player()
        self._lock = threading.Lock()
        self._generation = 0
        self._speaking_gen: int | None = None
        self.last_error = ""

    @property
    def is_speaking(self) -> bool:
        return self._speaking_gen is not None

    def _is_current(self, gen: int) -> bool:
        with self._lock:
            return gen == self._generation

    def speak(self, text: str) -> None:
        text = clean_for_speech(text)
        if not text:
            return
        self._player.stop()
        with self._lock:
            self._generation += 1
            gen = self._generation
            self._speaking_gen = gen
        threading.Thread(target=self._run, args=(text, gen), daemon=True).start()

    def stop(self) -> None:
        """Stop speaking now (also use this for the Emergency Stop button)."""
        with self._lock:
            self._generation += 1
            self._speaking_gen = None
        self._player.stop()

    def _run(self, text: str, gen: int) -> None:
        path = os.path.join(tempfile.gettempdir(), f"jarvis_tts_{uuid.uuid4().hex}.mp3")
        try:
            voice = pick_voice(text, self._urdu, self._english)
            self._synth(text, voice, self._rate, self._volume, path)
            if not self._is_current(gen):
                return
            if not self._player.play(path):
                raise RuntimeError("audio playback failed")
            self.last_error = ""
        except Exception as exc:  # never crash the app because of voice
            self.last_error = type(exc).__name__
            log.warning("Neural voice unavailable (%s)", type(exc).__name__)
            use_fallback = self._fallback and (self._fallback_for_urdu or not has_urdu_script(text))
            if use_fallback and self._is_current(gen):
                try:
                    self._fallback(text)
                except Exception as fb_exc:
                    log.warning("Fallback voice failed (%s)", type(fb_exc).__name__)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
            with self._lock:
                if self._speaking_gen == gen:
                    self._speaking_gen = None


if __name__ == "__main__":
    import time

    sample = " ".join(sys.argv[1:]) or "السلام علیکم، میں جارویس ہوں۔ آپ کی کیا مدد کر سکتا ہوں؟"
    speaker = NeuralSpeaker()
    speaker.speak(sample)
    while speaker.is_speaking:
        time.sleep(0.1)
    print("Voice OK" if not speaker.last_error else f"Voice problem: {speaker.last_error}")