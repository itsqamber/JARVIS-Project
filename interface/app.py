"""JARVIS Phase 6 Desktop UI: Real AI Chat, Voice (PTT + TTS), Activity Panel, Privacy Dashboard."""
from __future__ import annotations

import sys
import time
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.ai_engine import AIError, create_provider
from core.assistant import Assistant
from core.configuration import APP_NAME, load_settings
from core.logging_setup import setup_logging
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools.builtin import build_registry
from voice.listener import Listener
from voice.speaker import Speaker


class PrivacyState:
    """In-memory privacy toggles controlled by the user."""

    def __init__(self) -> None:
        self.mic_allowed = True
        self.tts_allowed = True
        self.screen_allowed = False  # off by default until Phase 10
        self.camera_allowed = False  # off by default
        self.memory_allowed = True


class JarvisWindow(QMainWindow):
    def __init__(self, reply_fn: Callable[[str], str] | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} Assistant")
        self.resize(900, 580)

        self.settings = load_settings()
        self.log = setup_logging(self.settings)
        self.store = MemoryStore(self.settings.data_dir / "jarvis.db")
        self.audit = AuditLog(self.store)
        self.stop = EmergencyStop()
        self.registry = build_registry(self.settings, self.audit, self.stop)
        self.speaker = Speaker()
        self.listener = Listener(duration=5.0, language="en-US")
        self.privacy = PrivacyState()

        self.assistant: Assistant | None = None
        self._base_prompt = ""
        self._ai_status = "AI offline (using local tools only)"

        if reply_fn is None:
            try:
                provider = create_provider(self.settings)
                self.assistant = Assistant(provider)
                self._base_prompt = self.assistant.conversation.system_prompt
                self._refresh_memory_prompt()
                self._ai_status = f"AI connected: {self.settings.ai_provider} / {self.settings.ai_model}"
            except AIError as exc:
                self._ai_status = f"AI setup issue: {exc}"

        self._reply_fn = reply_fn or self._default_reply

        self._build_ui()
        self.log_activity("JARVIS UI started.")
        self.log_activity(self._ai_status)

    def _refresh_memory_prompt(self) -> None:
        if self.assistant is None:
            return
        if self.privacy.memory_allowed:
            facts = [m["text"] for m in self.store.list_memories()]
            extra = (
                "\nFacts the user asked you to remember:\n" + "\n".join(f"- {t}" for t in facts)
                if facts
                else ""
            )
            self.assistant.conversation.system_prompt = self._base_prompt + extra
        else:
            self.assistant.conversation.system_prompt = self._base_prompt

    def _default_reply(self, text: str) -> str:
        low = text.lower().strip()
        if low in ("time", "what time is it", "current time"):
            return self.registry.run("current_time")
        if low in ("system", "sysinfo", "system info"):
            return self.registry.run("system_info")
        if self.assistant is not None:
            self._refresh_memory_prompt()
            return self.assistant.ask(text)
        return f"Echo: {text} ({self._ai_status})"

    def _build_ui(self) -> None:
        tabs = QTabWidget()
        tabs.addTab(self._build_chat_tab(), "Chat & Activity")
        tabs.addTab(self._build_privacy_tab(), "Privacy Dashboard")
        self.setCentralWidget(tabs)

    def _build_chat_tab(self) -> QWidget:
        root = QWidget()
        layout = QVBoxLayout(root)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Chat area
        chat_box = QWidget()
        chat_layout = QVBoxLayout(chat_box)
        self.chat_view = QTextEdit()
        self.chat_view.setReadOnly(True)
        chat_layout.addWidget(QLabel("Conversation"))
        chat_layout.addWidget(self.chat_view)

        input_row = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type a message and press Enter...")
        self.input_field.returnPressed.connect(self.on_send)
        send_btn = QPushButton("Send")
        send_btn.clicked.connect(self.on_send)
        mic_btn = QPushButton("Mic (5s)")
        mic_btn.clicked.connect(self.on_mic)
        input_row.addWidget(self.input_field)
        input_row.addWidget(send_btn)
        input_row.addWidget(mic_btn)
        chat_layout.addLayout(input_row)

        # Right: Activity panel
        act_box = QWidget()
        act_layout = QVBoxLayout(act_box)
        act_layout.addWidget(QLabel("Real-Time Activity"))
        self.activity_list = QListWidget()
        act_layout.addWidget(self.activity_list)

        self.stop_btn = QPushButton("EMERGENCY STOP")
        self.stop_btn.setStyleSheet("background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;")
        self.stop_btn.clicked.connect(self.on_toggle_stop)
        act_layout.addWidget(self.stop_btn)

        splitter.addWidget(chat_box)
        splitter.addWidget(act_box)
        splitter.setSizes([600, 300])
        layout.addWidget(splitter)
        return root

    def _build_privacy_tab(self) -> QWidget:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel("Control what JARVIS is allowed to access:"))

        self.cb_mic = QCheckBox("Allow Microphone (Push-to-Talk)")
        self.cb_mic.setChecked(self.privacy.mic_allowed)
        self.cb_mic.toggled.connect(lambda v: self._set_privacy("mic_allowed", v, "Microphone"))

        self.cb_tts = QCheckBox("Allow Voice Output (TTS)")
        self.cb_tts.setChecked(self.privacy.tts_allowed)
        self.cb_tts.toggled.connect(self._on_tts_toggle)

        self.cb_mem = QCheckBox("Allow Long-Term Memory (SQLite)")
        self.cb_mem.setChecked(self.privacy.memory_allowed)
        self.cb_mem.toggled.connect(lambda v: self._set_privacy("memory_allowed", v, "Memory"))

        self.cb_screen = QCheckBox("Allow Screen Vision (Off by default)")
        self.cb_screen.setChecked(self.privacy.screen_allowed)
        self.cb_screen.toggled.connect(lambda v: self._set_privacy("screen_allowed", v, "Screen Vision"))

        self.cb_cam = QCheckBox("Allow Camera (Off by default)")
        self.cb_cam.setChecked(self.privacy.camera_allowed)
        self.cb_cam.toggled.connect(lambda v: self._set_privacy("camera_allowed", v, "Camera"))

        for cb in (self.cb_mic, self.cb_tts, self.cb_mem, self.cb_screen, self.cb_cam):
            layout.addWidget(cb)

        layout.addStretch()
        return root

    def _set_privacy(self, attr: str, value: bool, label: str) -> None:
        setattr(self.privacy, attr, bool(value))
        if attr == "memory_allowed":
            self._refresh_memory_prompt()
        self.log_activity(f"Privacy: {label} -> {'ON' if value else 'OFF'}")

    def _on_tts_toggle(self, value: bool) -> None:
        self.privacy.tts_allowed = bool(value)
        self.speaker.set_enabled(bool(value))
        self.log_activity(f"Privacy: Voice Output -> {'ON' if value else 'OFF'}")

    def log_activity(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.activity_list.addItem(f"[{stamp}] {message}")
        self.activity_list.scrollToBottom()

    def on_send(self) -> None:
        text = self.input_field.text().strip()
        if not text:
            return
        self.input_field.clear()
        self.chat_view.append(f"<b>You:</b> {text}")
        self.log_activity(f"User sent message ({len(text)} chars)")
        QApplication.processEvents()
        try:
            reply = self._reply_fn(text)
        except AIError as exc:
            reply = f"AI Error: {exc}"
            self.log_activity(f"AI error: {exc}")
        except Exception as exc:
            reply = f"Error: {exc}"
            self.log_activity(f"Reply error: {type(exc).__name__}")
        self.chat_view.append(f"<b>{APP_NAME}:</b> {reply}")
        if self.privacy.tts_allowed:
            self.speaker.speak(reply)

    def on_mic(self) -> None:
        if not self.privacy.mic_allowed:
            self.log_activity("Mic blocked by Privacy Dashboard.")
            self.chat_view.append("<i>Microphone is disabled in Privacy Dashboard.</i>")
            return
        self.log_activity("Listening for 5 seconds...")
        QApplication.processEvents()
        text = self.listener.listen_once()
        if text:
            self.input_field.setText(text)
            self.log_activity(f"Heard: {text}")
            self.on_send()
        else:
            self.log_activity("No clear speech detected.")

    def on_toggle_stop(self) -> None:
        if self.stop.active:
            self.stop.reset()
            self.stop_btn.setText("EMERGENCY STOP")
            self.stop_btn.setStyleSheet("background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;")
            self.log_activity("Emergency stop RESET.")
        else:
            self.stop.trigger()
            self.stop_btn.setText("RESET STOP (ACTIVE)")
            self.stop_btn.setStyleSheet("background-color: #15803d; color: white; font-weight: bold; padding: 6px;")
            self.log_activity("EMERGENCY STOP TRIGGERED! All tools blocked.")

    def closeEvent(self, event) -> None:  # noqa: N802
        self.store.close()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    window = JarvisWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())