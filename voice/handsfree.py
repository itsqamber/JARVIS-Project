"""Hands-free listening: records one spoken phrase at a time, with no fixed time limit.

EnergyRecorder     records from the microphone until you stop talking (needs sounddevice)
HandsFreeListener  background loop: record -> transcribe -> on_text, with pause/resume/stop

Callbacks run on the listener thread. A window toolkit must hand results to its own
thread (for example tkinter's root.after). Call pause() while JARVIS speaks so it
does not hear itself, and resume() afterwards.
"""
from __future__ import annotations

import array
import io
import logging
import math
import threading
import wave
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Callable

log = logging.getLogger("jarvis.listener")


class State(Enum):
    OFF = "off"
    LISTENING = "listening"
    PAUSED = "paused"
    BUSY = "thinking"


@dataclass(frozen=True)
class Utterance:
    pcm: bytes          # 16-bit mono samples
    rate: int = 16000

    def to_wav_bytes(self) -> bytes:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.rate)
            wav.writeframes(self.pcm)
        return buffer.getvalue()


def rms_level(pcm: bytes) -> float:
    usable = len(pcm) - len(pcm) % 2
    if usable <= 0:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm[:usable])
    return math.sqrt(sum(s * s for s in samples) / len(samples))


class EnergyRecorder:
    """Starts when you speak, ends after `silence_s` of quiet. Not tested on real hardware by the author:
    if it cuts you off or hears noise, adjust silence_s or threshold."""

    def __init__(self, rate: int = 16000, frame_ms: int = 30, silence_s: float = 0.9,
                 max_s: float = 30.0, min_speech_ms: int = 250,
                 threshold: float | None = None, min_threshold: float = 400.0) -> None:
        self.rate, self.frame_ms = rate, frame_ms
        self.silence_s, self.max_s, self.min_speech_ms = silence_s, max_s, min_speech_ms
        self.threshold, self.min_threshold = threshold, min_threshold
        self._auto: float | None = None

    def recalibrate(self) -> None:
        self._auto = None

    def _calibrate(self, stream, frame: int) -> float:
        levels = [rms_level(bytes(stream.read(frame)[0])) for _ in range(10)]
        self._auto = max(self.min_threshold, 2.5 * sum(levels) / len(levels))
        return self._auto

    def __call__(self, should_stop: Callable[[], bool]) -> Utterance | None:
        import sounddevice as sd

        frame = int(self.rate * self.frame_ms / 1000)
        quiet_limit = int(self.silence_s * 1000 / self.frame_ms)
        max_frames = int(self.max_s * 1000 / self.frame_ms)
        pre: deque[bytes] = deque(maxlen=6)  # keeps the first syllable
        voiced: list[bytes] = []
        started = finished = False
        quiet = loud_frames = 0
        with sd.RawInputStream(samplerate=self.rate, channels=1, dtype="int16", blocksize=frame) as stream:
            threshold = self.threshold
            if threshold is None:
                threshold = self._auto if self._auto is not None else self._calibrate(stream, frame)
            while not should_stop():
                chunk = bytes(stream.read(frame)[0])
                loud = rms_level(chunk) > threshold
                if not started:
                    pre.append(chunk)
                    if loud:
                        started = True
                        voiced.extend(pre)
                        loud_frames = 1
                    continue
                voiced.append(chunk)
                if loud:
                    loud_frames += 1
                    quiet = 0
                else:
                    quiet += 1
                if quiet >= quiet_limit or len(voiced) >= max_frames:
                    finished = True
                    break
        if not (started and finished) or loud_frames * self.frame_ms < self.min_speech_ms:
            return None
        return Utterance(b"".join(voiced), self.rate)


class HandsFreeListener:
    def __init__(self, record: Callable[[Callable[[], bool]], object],
                 transcribe: Callable[[object], str], on_text: Callable[[str], None],
                 on_state: Callable[[State], None] | None = None,
                 on_error: Callable[[str], None] | None = None,
                 wake_word: str | None = None) -> None:
        self._record, self._transcribe, self._on_text = record, transcribe, on_text
        self._on_state, self._on_error = on_state, on_error
        self._wake = (wake_word or "").strip().lower()
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = State.OFF

    @property
    def state(self) -> State:
        return self._state

    def _set(self, state: State) -> None:
        self._state = state
        if self._on_state:
            try:
                self._on_state(state)
            except Exception:
                log.warning("on_state callback failed")

    def _should_stop(self) -> bool:
        return self._stop.is_set() or self._paused.is_set()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._paused.clear()
        self._set(State.LISTENING)
        self._thread = threading.Thread(target=self._run, name="jarvis-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=3)
        self._thread = None
        self._set(State.OFF)

    def pause(self) -> None:
        """Call when JARVIS starts speaking. Interrupts any recording in progress."""
        self._paused.set()
        self._set(State.PAUSED)

    def resume(self) -> None:
        self._paused.clear()
        if not self._stop.is_set():
            self._set(State.LISTENING)

    def _apply_wake(self, text: str) -> str:
        text = text.strip()
        if not self._wake:
            return text
        if text.lower().startswith(self._wake):
            end = len(self._wake)
            if len(text) == end or not text[end].isalnum():
                return text[end:].lstrip(" ,.:;!-")
        return ""

    def _fail(self, what: str, exc: Exception) -> None:
        message = f"{what} failed: {type(exc).__name__}"
        log.warning(message)
        if self._on_error:
            self._on_error(message)

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                if self._paused.is_set():
                    self._stop.wait(0.05)
                    continue
                try:
                    utterance = self._record(self._should_stop)
                except Exception as exc:
                    self._fail("Microphone", exc)
                    break
                if utterance is None or self._should_stop():
                    continue  # nothing heard, or JARVIS started speaking: drop it
                self._set(State.BUSY)
                try:
                    text = self._apply_wake(self._transcribe(utterance) or "")
                except Exception as exc:
                    self._fail("Speech recognition", exc)
                    text = ""
                if text:
                    try:
                        self._on_text(text)
                    except Exception as exc:
                        self._fail("Handling your message", exc)
                if not self._stop.is_set() and not self._paused.is_set():
                    self._set(State.LISTENING)
        finally:
            self._set(State.OFF)
