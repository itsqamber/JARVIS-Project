"""Phase 15B tests: Power Mode, uploads, hands-free listener."""
import array
import io
import queue
import time
import wave

import pytest

import interface.uploads as uploads
from core.power_mode import PowerMode
from interface.uploads import UploadError, UploadManager
from voice.handsfree import HandsFreeListener, State, Utterance, rms_level

RISKS = {"ping": "low", "open_app": "medium", "wipe": "high"}


def wait_until(cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def make_record(q):
    def record(should_stop):
        while not should_stop():
            try:
                return q.get(timeout=0.02)
            except queue.Empty:
                pass
        return None
    return record


def test_power_mode_auto_approves_low_and_medium_only_when_enabled():
    asked = []
    power = PowerMode(RISKS.__getitem__, lambda n, a: asked.append(n) or False)
    assert power.confirm("open_app", {}) is False and asked == ["open_app"]  # off: asks
    power.enable()
    assert power.confirm("open_app", {}) is True
    assert power.confirm("ping", {}) is True
    assert asked == ["open_app"]


def test_high_risk_and_unknown_tools_always_ask():
    asked = []
    power = PowerMode(RISKS.__getitem__, lambda n, a: asked.append(n) or False)
    power.enable()
    assert power.confirm("wipe", {}) is False
    assert power.confirm("mystery", {}) is False  # unknown = high
    assert asked == ["wipe", "mystery"]


def test_emergency_stop_switches_power_mode_off():
    stopped = [False]
    power = PowerMode(RISKS.__getitem__, lambda n, a: False, is_stopped=lambda: stopped[0])
    power.enable()
    stopped[0] = True
    assert power.confirm("ping", {}) is False
    assert not power.enabled
    stopped[0] = False
    assert not power.enabled  # stays off until the user enables it again


def test_upload_add_list_read_and_unique_names(tmp_path):
    src = tmp_path / "My Notes!.txt"
    src.write_text("hello", encoding="utf-8")
    mgr = UploadManager(tmp_path / "ws")
    dest = mgr.add(src)
    assert dest.parent == mgr.folder and dest.name == "My_Notes_.txt"
    assert mgr.read_text(dest.name) == "hello"
    second = mgr.add(src)
    assert second != dest and len(mgr.list()) == 2


def test_upload_rejects_bad_files(tmp_path, monkeypatch):
    mgr = UploadManager(tmp_path / "ws")
    exe = tmp_path / "run.exe"
    exe.write_bytes(b"MZ")
    empty = tmp_path / "e.txt"
    empty.write_text("")
    big = tmp_path / "b.txt"
    big.write_text("x" * 50)
    for bad in (exe, empty, tmp_path / "missing.txt", tmp_path):
        with pytest.raises(UploadError):
            mgr.add(bad)
    monkeypatch.setattr(uploads, "MAX_BYTES", 10)
    with pytest.raises(UploadError):
        mgr.add(big)
    assert mgr.list() == []


def test_upload_read_is_confined_and_text_only(tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    img = tmp_path / "p.png"
    img.write_bytes(b"\x89PNG")
    mgr = UploadManager(tmp_path / "ws")
    mgr.add(img)
    with pytest.raises(UploadError):
        mgr.read_text("../secret.txt")
    with pytest.raises(UploadError):
        mgr.read_text("p.png")


def test_listener_delivers_text_and_ignores_audio_while_paused():
    q, got, states = queue.Queue(), [], []
    ln = HandsFreeListener(make_record(q), lambda u: u, got.append, on_state=states.append)
    ln.start()
    q.put("salam")
    assert wait_until(lambda: got == ["salam"])
    ln.pause()
    q.put("heard myself")
    time.sleep(0.2)
    assert got == ["salam"] and State.PAUSED in states
    ln.stop()
    assert states[-1] == State.OFF


def test_listener_wake_word():
    q, got = queue.Queue(), []
    ln = HandsFreeListener(make_record(q), lambda u: u, got.append, wake_word="jarvis")
    ln.start()
    for phrase in ("kholo notepad", "Jarvis, kholo notepad", "jarvisx nahi"):
        q.put(phrase)
    assert wait_until(q.empty)
    time.sleep(0.15)
    ln.stop()
    assert got == ["kholo notepad"]


def test_listener_reports_microphone_failure():
    errors = []

    def broken(should_stop):
        raise OSError("no mic")

    ln = HandsFreeListener(broken, lambda u: u, lambda t: None, on_error=errors.append)
    ln.start()
    assert wait_until(lambda: errors and ln.state == State.OFF)
    assert "OSError" in errors[0]


def test_rms_and_wav_helpers():
    loud = array.array("h", [10000, -10000] * 50).tobytes()
    assert rms_level(bytes(200)) == 0 and rms_level(b"") == 0 and rms_level(loud) > 9000
    wav = Utterance(pcm=loud, rate=16000).to_wav_bytes()
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
