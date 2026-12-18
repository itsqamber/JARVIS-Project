"""Phase 5B tests: push-to-talk listener (mocked, no microphone needed)."""
import sys
import types

from voice.listener import Listener


def test_listener_returns_transcribed_text(monkeypatch):
    class FakeArray:
        def tobytes(self):
            return b"\x00\x00" * 16

    fake_np = types.SimpleNamespace(
        int16="int16",
        asarray=lambda data, dtype=None: FakeArray(),
    )
    fake_sd = types.SimpleNamespace(
        rec=lambda frames, samplerate, channels, dtype: b"",
        wait=lambda: None,
    )

    class FakeRecognizer:
        def recognize_google(self, audio_data, language="en-US"):
            return "  hello jarvis  "

    fake_sr = types.SimpleNamespace(
        AudioData=lambda raw, rate, width: (raw, rate, width),
        Recognizer=FakeRecognizer,
    )

    monkeypatch.setitem(sys.modules, "numpy", fake_np)
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sd)
    monkeypatch.setitem(sys.modules, "speech_recognition", fake_sr)

    listener = Listener(duration=1.0)
    assert listener.listen_once() == "hello jarvis"


def test_listener_handles_missing_deps_gracefully(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", None)
    listener = Listener(duration=1.0)
    assert listener.listen_once() == ""