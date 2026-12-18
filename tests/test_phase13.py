"""Phase 13 tests - neural voice logic (no internet, no sound needed)."""
import os
import threading
import time

from voice.neural_tts import (
    ENGLISH_VOICE, URDU_VOICE, NeuralSpeaker, clean_for_speech, pick_voice, split_reply,
)

URDU = "\u0633\u0644\u0627\u0645 \u062f\u0648\u0633\u062a"  # Urdu script sample


class FakePlayer:
    def __init__(self):
        self.played, self.stops = [], 0

    def play(self, path):
        assert os.path.exists(path)
        self.played.append(path)
        return True

    def stop(self):
        self.stops += 1


def _wait_idle(speaker, timeout=3.0):
    end = time.time() + timeout
    while speaker.is_speaking and time.time() < end:
        time.sleep(0.01)
    assert not speaker.is_speaking


def _ok_synth(calls):
    def synth(text, voice, rate, volume, out_path):
        calls.append(voice)
        with open(out_path, "wb") as f:
            f.write(b"x")
    return synth


def test_split_reply_hides_urdu_line():
    shown, spoken = split_reply(f"Main theek hoon.\nURDU: {URDU}")
    assert shown == "Main theek hoon."
    assert spoken == URDU
    shown, spoken = split_reply("Just English.")
    assert shown == spoken == "Just English."
    shown, spoken = split_reply(f"URDU: {URDU}")
    assert shown == spoken == URDU


def test_clean_for_speech_and_voice_choice():
    cleaned = clean_for_speech("**Hello** see https://example.com `code` # done")
    assert "http" not in cleaned and "*" not in cleaned and "`" not in cleaned
    long_text = "Sentence one. " * 100
    out = clean_for_speech(long_text, max_chars=200)
    assert len(out) <= 200 and out.endswith(".")
    assert pick_voice(URDU) == URDU_VOICE
    assert pick_voice("hello") == ENGLISH_VOICE


def test_speaker_synthesizes_plays_and_cleans_up():
    voices, player = [], FakePlayer()
    speaker = NeuralSpeaker(synth=_ok_synth(voices), player=player)
    speaker.speak(URDU)
    _wait_idle(speaker)
    assert voices == [URDU_VOICE]
    assert len(player.played) == 1
    assert not os.path.exists(player.played[0])  # temp file removed
    assert speaker.last_error == ""


def test_fallback_used_for_english_but_not_urdu_script():
    def broken(text, voice, rate, volume, out_path):
        raise ConnectionError("offline")

    spoken = []
    speaker = NeuralSpeaker(synth=broken, player=FakePlayer(), fallback=spoken.append)
    speaker.speak("hello there")
    _wait_idle(speaker)
    assert spoken == ["hello there"]
    assert speaker.last_error == "ConnectionError"
    speaker.speak(URDU)
    _wait_idle(speaker)
    assert spoken == ["hello there"]  # Urdu script is not sent to a local voice by default


def test_stop_cancels_pending_speech():
    gate, done, player = threading.Event(), threading.Event(), FakePlayer()

    def slow(text, voice, rate, volume, out_path):
        gate.wait(2)
        with open(out_path, "wb") as f:
            f.write(b"x")
        done.set()

    speaker = NeuralSpeaker(synth=slow, player=player)
    speaker.speak("hello there")
    speaker.stop()
    assert not speaker.is_speaking
    gate.set()
    assert done.wait(2)
    time.sleep(0.2)
    assert player.played == []