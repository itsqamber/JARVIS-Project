"""Push-to-talk speech-to-text using sounddevice + SpeechRecognition (free tier)."""
from __future__ import annotations

import logging

log = logging.getLogger("jarvis.voice")


class Listener:
    """Record a short clip from the default microphone and transcribe it."""

    def __init__(self, sample_rate: int = 16000, duration: float = 5.0, language: str = "en-US") -> None:
        self._sample_rate = sample_rate
        self._duration = duration
        self._language = language

    def listen_once(self) -> str:
        """Record for `duration` seconds and return transcribed text (or empty string on failure)."""
        try:
            import numpy as np
            import sounddevice as sd
            import speech_recognition as sr

            print(f"[Listening for {self._duration:.0f}s... speak now]")
            recording = sd.rec(
                int(self._duration * self._sample_rate),
                samplerate=self._sample_rate,
                channels=1,
                dtype="int16",
            )
            sd.wait()

            audio_bytes = np.asarray(recording, dtype=np.int16).tobytes()
            audio_data = sr.AudioData(audio_bytes, self._sample_rate, 2)

            recognizer = sr.Recognizer()
            text = recognizer.recognize_google(audio_data, language=self._language)
            return text.strip()
        except Exception as exc:
            log.warning("STT failed (%s): %s", type(exc).__name__, exc)
            return ""