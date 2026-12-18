"""Phase 6 tests: privacy state defaults and UI helpers (headless-safe)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from interface.app import JarvisWindow, PrivacyState


def _get_app():
    return QApplication.instance() or QApplication([])


def test_privacy_defaults():
    p = PrivacyState()
    assert p.mic_allowed is True
    assert p.tts_allowed is True
    assert p.memory_allowed is True
    assert p.screen_allowed is False
    assert p.camera_allowed is False


def test_window_send_and_stop(monkeypatch):
    _get_app()
    win = JarvisWindow(reply_fn=lambda text: f"ok:{text}")
    win.privacy.tts_allowed = False  # avoid audio during test
    win.input_field.setText("hello")
    win.on_send()
    assert "ok:hello" in win.chat_view.toPlainText()

    win.on_toggle_stop()
    assert win.stop.active is True
    win.on_toggle_stop()
    assert win.stop.active is False
    win.close()