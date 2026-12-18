"""Phase 5A tests: offline TTS wrapper (mocked, no audio hardware needed)."""
import sys
import types

from voice.speaker import Speaker


def test_speaker_disabled_skips(monkeypatch):
    speaker = Speaker()
    speaker.set_enabled(False)
    assert speaker.speak("Hello") is False


def test_speaker_empty_text_skips():
    speaker = Speaker()
    assert speaker.speak("   ") is False


def test_speaker_calls_pyttsx3(monkeypatch):
    spoken = []

    class FakeEngine:
        def setProperty(self, name, value):
            pass

        def say(self, text):
            spoken.append(text)

        def runAndWait(self):
            pass

        def stop(self):
            pass

    fake_mod = types.SimpleNamespace(init=lambda: FakeEngine())
    monkeypatch.setitem(sys.modules, "pyttsx3", fake_mod)

    speaker = Speaker()
    assert speaker.speak("Assalam o Alaikum") is True
    assert spoken == ["Assalam o Alaikum"]