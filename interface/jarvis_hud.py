"""JARVIS Phase 12: Sci-Fi Animated Arc Reactor HUD with Neural TTS, Voice Loop & Live Tools."""
from __future__ import annotations

import io
import math
import sys
import threading
import wave

from core.agents import AgentRouter, build_contextual_prompt
from core.ai_engine import create_provider
from core.configuration import load_settings
from interface.workspace_tabs import WorkspaceController, build_workspace_tabs
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools import builtin as builtin_tools
from tools.documents import register_document_tools
from tools.manager import PersonalManager, register_manager_tools
from tools.registry import ToolRegistry
from tools.research import register_research_tools
from voice.neural_tts import NeuralSpeaker, SPEECH_PROMPT_SUFFIX, split_reply

BASE_SYSTEM_PROMPT = (
    "You are JARVIS. Reply in natural, respectful, concise Roman Urdu "
    "matching the user's tone. Never switch to awkward robotic English "
    "unless asked for code."
)


def _register_builtins_safe(registry: ToolRegistry, approved_dirs) -> None:
    for fn_name in (
        "register_builtin_tools",
        "register_builtins",
        "register_tools",
        "register",
    ):
        fn = getattr(builtin_tools, fn_name, None)
        if callable(fn):
            try:
                fn(registry, approved_dirs)
            except TypeError:
                fn(registry)
            return


def _run_tool_safe(registry: ToolRegistry, name: str, fallback: str) -> str:
    try:
        return str(registry.run(name))
    except Exception:
        return fallback


def run_hud() -> int:
    try:
        from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
        from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
        from PySide6.QtWidgets import (
            QApplication,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QMainWindow,
            QPushButton,
            QSplitter,
            QTextEdit,
            QVBoxLayout,
            QWidget,
        )
    except Exception as exc:
        print(f"PySide6 is required for --hud: {exc}")
        return 1

    settings = load_settings()
    db_path = settings.data_dir / "jarvis.db"
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    store = MemoryStore(str(db_path))
    audit = AuditLog(store)
    stop = EmergencyStop()
    registry = ToolRegistry(audit, stop, confirm=lambda _n, _a: True)
    manager = PersonalManager(store)
    router = AgentRouter()
    controller = WorkspaceController(settings.approved_dirs, manager, router)

    _register_builtins_safe(registry, settings.approved_dirs)
    register_document_tools(registry, settings.approved_dirs, audit, stop)
    register_research_tools(registry)
    register_manager_tools(registry, manager)

    ai = create_provider(settings)

    class Signals(QObject):
        reply_ready = Signal(str)
        status_changed = Signal(str)
        state_changed = Signal(str)
        heard_text = Signal(str)

    signals = Signals()
    voice_mode = {"enabled": False}
    prompt_state = {"base": BASE_SYSTEM_PROMPT}

    # 2) Fallback pyttsx3 function passed into NeuralSpeaker
    def _old_speak(text: str) -> None:
        try:
            import pyttsx3  # type: ignore[import-not-found]

            engine = pyttsx3.init()
            engine.setProperty("rate", 172)
            engine.say(text[:350])
            engine.runAndWait()
        except Exception:
            pass

    speaker = NeuralSpeaker(fallback=_old_speak)

    class ArcReactorWidget(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.setMinimumSize(320, 320)
            self._angle = 0.0
            self._pulse = 0.0
            self._state = "idle"
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._tick)
            self._timer.start(30)

        def set_state(self, state: str) -> None:
            self._state = state

        def _tick(self) -> None:
            # 6) Sync speaking indicator directly with NeuralSpeaker
            if speaker.is_speaking:
                self._state = "speaking"
            elif self._state == "speaking":
                self._state = "idle"

            speed = {
                "idle": 1.2,
                "listening": 2.8,
                "thinking": 6.5,
                "speaking": 4.2,
            }.get(self._state, 1.2)
            self._angle = (self._angle + speed) % 360.0
            self._pulse = (self._pulse + 0.12) % (2 * math.pi)
            self.update()

        def paintEvent(self, _event) -> None:  # noqa: N802
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            w, h = self.width(), self.height()
            cx, cy = w / 2.0, h / 2.0
            base_r = min(w, h) * 0.38

            color_map = {
                "idle": QColor(0, 210, 255),
                "listening": QColor(0, 255, 160),
                "thinking": QColor(255, 180, 40),
                "speaking": QColor(0, 240, 255),
            }
            main_col = color_map.get(self._state, QColor(0, 210, 255))
            pulse_scale = 1.0 + 0.05 * math.sin(
                self._pulse * (2.5 if self._state == "speaking" else 1.0)
            )

            p.fillRect(self.rect(), QColor(8, 12, 20))
            grad = QRadialGradient(QPointF(cx, cy), base_r * 1.45 * pulse_scale)
            glow = QColor(main_col)
            glow.setAlpha(95)
            grad.setColorAt(0.0, glow)
            grad.setColorAt(1.0, QColor(8, 12, 20, 0))
            p.setBrush(grad)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(cx, cy), base_r * 1.45, base_r * 1.45)

            pen = QPen(main_col, 3)
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.save()
            p.translate(cx, cy)
            p.rotate(self._angle)
            r1 = base_r * 1.05
            p.drawEllipse(QRectF(-r1, -r1, r1 * 2, r1 * 2))
            p.restore()

            pen2 = QPen(main_col, 4)
            p.setPen(pen2)
            p.save()
            p.translate(cx, cy)
            p.rotate(-self._angle * 1.6)
            r2 = base_r * 0.78
            for start in (0, 120, 240):
                p.drawArc(QRectF(-r2, -r2, r2 * 2, r2 * 2), start * 16, 75 * 16)
            p.restore()

            core_r = base_r * 0.36 * pulse_scale
            core_grad = QRadialGradient(QPointF(cx, cy), core_r)
            core_grad.setColorAt(0.0, QColor(255, 255, 255, 240))
            core_grad.setColorAt(0.45, main_col)
            core_grad.setColorAt(
                1.0, QColor(main_col.red(), main_col.green(), main_col.blue(), 40)
            )
            p.setBrush(core_grad)
            p.setPen(QPen(main_col, 2))
            p.drawEllipse(QPointF(cx, cy), core_r, core_r)

            p.setPen(QColor(220, 248, 255))
            p.setFont(QFont("Segoe UI", 10, QFont.Bold))
            p.drawText(
                QRectF(0, cy + base_r + 16, w, 28),
                Qt.AlignCenter,
                f"J.A.R.V.I.S.  //  {self._state.upper()}",
            )

    app = QApplication.instance() or QApplication(sys.argv)
    win = QMainWindow()
    win.setWindowTitle("J.A.R.V.I.S. — Holographic Command Center")
    win.resize(1120, 680)
    win.setStyleSheet(
        """
        QMainWindow, QWidget { background-color: #080c14; color: #d8f3ff; font-family: 'Segoe UI'; }
        QTextEdit, QLineEdit { background-color: #0f1726; border: 1px solid #1e425e; border-radius: 6px; padding: 6px; color: #e8fbff; }
        QPushButton { background-color: #0c354a; border: 1px solid #00d2ff; border-radius: 6px; padding: 8px 14px; color: #e8fbff; font-weight: bold; }
        QPushButton:hover { background-color: #145473; }
        QTabWidget::pane { border: 1px solid #1e425e; }
        QTabBar::tab { background: #0f1726; padding: 8px 12px; border: 1px solid #1e425e; }
        QTabBar::tab:selected { background: #0c354a; color: #00e5ff; }
        """
    )

    root_splitter = QSplitter(Qt.Horizontal)

    left = QWidget()
    left_layout = QVBoxLayout(left)
    reactor = ArcReactorWidget()
    status_lbl = QLabel("Online. Ready for voice or text commands.")
    status_lbl.setStyleSheet("color: #00e5ff; font-size: 12px;")

    chat_log = QTextEdit()
    chat_log.setReadOnly(True)
    chat_log.append("<b>JARVIS:</b> Systems online, sir. Roman Urdu ya English mein baat karein.")

    input_row = QHBoxLayout()
    prompt_box = QLineEdit()
    prompt_box.setPlaceholderText("Ask JARVIS anything or give a command...")
    send_btn = QPushButton("Send")
    mic_btn = QPushButton("🎤 Speak")
    voice_btn = QPushButton("🔇 Voice OFF")
    stop_btn = QPushButton("STOP")
    stop_btn.setStyleSheet("background-color: #5c1018; border: 1px solid #ff3b5c;")

    input_row.addWidget(prompt_box, 1)
    input_row.addWidget(send_btn)
    input_row.addWidget(mic_btn)
    input_row.addWidget(voice_btn)
    input_row.addWidget(stop_btn)

    left_layout.addWidget(reactor, 3)
    left_layout.addWidget(status_lbl)
    left_layout.addWidget(chat_log, 4)
    left_layout.addLayout(input_row)

    tabs = build_workspace_tabs(controller)
    root_splitter.addWidget(left)
    root_splitter.addWidget(tabs)
    root_splitter.setStretchFactor(0, 3)
    root_splitter.setStretchFactor(1, 2)
    win.setCentralWidget(root_splitter)

    def show_jarvis_message(reply: str) -> None:
        # 4) Split display text and spoken text
        shown, spoken = split_reply(reply)
        chat_log.append(f"<b>JARVIS:</b> {shown}")
        status_lbl.setText("Online.")
        if voice_mode["enabled"] and spoken.strip():
            speaker.speak(spoken)
        else:
            reactor.set_state("idle")

    def handle_user_text(text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        chat_log.append(f"<b>You:</b> {cleaned}")
        prompt_box.clear()

        try:
            memories = [m["content"] for m in store.list_memories()[:15]]
        except Exception:
            memories = []
        try:
            tasks = [t["title"] for t in manager.list_tasks()[:10]]
        except Exception:
            tasks = []

        agent = controller.auto_route(cleaned)
        lower = cleaned.lower()

        if any(k in lower for k in ("time", "waqt", "baje")):
            ans = f"Abhi waqt hai: {_run_tool_safe(registry, 'current_time', 'unavailable')}."
            show_jarvis_message(ans)
            return
        if "system info" in lower or "pc info" in lower:
            ans = _run_tool_safe(registry, "system_info", "System info unavailable.")
            show_jarvis_message(ans)
            return
        if "my tasks" in lower or "list tasks" in lower:
            ans = manager.format_schedule_summary()
            show_jarvis_message(ans)
            return

        current_base_prompt = prompt_state["base"]

        def _think() -> None:
            signals.state_changed.emit("thinking")
            signals.status_changed.emit("Thinking...")
            try:
                sys_prompt = build_contextual_prompt(
                    current_base_prompt,
                    agent,
                    memories=memories,
                    open_tasks=tasks,
                )
                messages = [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": cleaned},
                ]
                ans = ai.chat(messages)
            except Exception as exc:
                ans = f"Masla aa gaya: {exc}"

            signals.reply_ready.emit(ans)

        threading.Thread(target=_think, daemon=True).start()

    def handle_mic() -> None:
        def _listen() -> None:
            signals.state_changed.emit("listening")
            signals.status_changed.emit("Listening (5s)...")
            try:
                import sounddevice as sd
                import speech_recognition as sr  # type: ignore[import-not-found]

                sample_rate = 16000
                seconds = 5
                audio_data = sd.rec(
                    int(seconds * sample_rate),
                    samplerate=sample_rate,
                    channels=1,
                    dtype="int16",
                )
                sd.wait()

                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(audio_data.tobytes())
                buf.seek(0)

                rec = sr.Recognizer()
                with sr.AudioFile(buf) as source:
                    audio = rec.record(source)
                spoken = rec.recognize_google(audio, language="ur-PK")
                signals.heard_text.emit(spoken)
            except Exception as exc:
                signals.status_changed.emit(f"Mic error ({type(exc).__name__}): text chat use karein.")
                signals.state_changed.emit("idle")

        threading.Thread(target=_listen, daemon=True).start()

    def _toggle_voice() -> None:
        # 3) Toggle voice + SPEECH_PROMPT_SUFFIX
        voice_mode["enabled"] = not voice_mode["enabled"]
        base = prompt_state["base"].replace(SPEECH_PROMPT_SUFFIX, "")
        prompt_state["base"] = base + (SPEECH_PROMPT_SUFFIX if voice_mode["enabled"] else "")
        if not voice_mode["enabled"]:
            speaker.stop()
        voice_btn.setText("🔊 Voice ON" if voice_mode["enabled"] else "🔇 Voice OFF")

    def _emergency_stop() -> None:
        # 5) Stop speaker on emergency stop
        stop.trigger()
        speaker.stop()
        reactor.set_state("idle")
        status_lbl.setText("EMERGENCY STOP activated.")

    signals.reply_ready.connect(show_jarvis_message)
    signals.status_changed.connect(status_lbl.setText)
    signals.state_changed.connect(reactor.set_state)
    signals.heard_text.connect(handle_user_text)

    send_btn.clicked.connect(lambda: handle_user_text(prompt_box.text()))
    prompt_box.returnPressed.connect(lambda: handle_user_text(prompt_box.text()))
    mic_btn.clicked.connect(handle_mic)
    voice_btn.clicked.connect(_toggle_voice)
    stop_btn.clicked.connect(_emergency_stop)

    win.show()
    exit_code = app.exec()
    # 5) Stop speaker on app exit
    speaker.stop()
    store.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run_hud())