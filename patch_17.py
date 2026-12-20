"""Phase 17 patcher. Run once from the project root:  python patch_17.py

1) core/ai_engine.py: the log now says WHY the AI service could not be reached, and the wait time is 90 s.
2) .env.example: documents the new optional settings (strong model, backup model, your city).

All-or-nothing: if an expected text is not found exactly once (and not already patched), NOTHING is written.
Backups: *.bak next to each file.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

ENGINE_EDITS = [
    ('''        except urllib.error.URLError:
            raise AIError("Cannot reach the AI service. Check your internet connection.") from None''',
     '''        except urllib.error.URLError as exc:
            log.warning("AI service unreachable: %s", getattr(exc, "reason", exc))
            raise AIError("Cannot reach the AI service. Check your internet connection.") from None'''),
    ("timeout: float = 60.0", "timeout: float = 90.0"),
]
ENV_LINES = """
# --- optional (JARVIS 2.0) ---
# A stronger model for hard requests (websites, code, long analysis). Leave empty to always use JARVIS_AI_MODEL.
JARVIS_AI_STRONG_MODEL=
# A backup model used when the main model is rate limited or temporarily failing.
JARVIS_AI_FALLBACK_MODEL=
# Your city, used for weather and prayer times.
JARVIS_CITY=
"""


def fail(message):
    print("[STOP] " + message)
    print("Nothing was changed.")
    sys.exit(1)


writes = []
engine = ROOT / "core" / "ai_engine.py"
if not engine.is_file():
    fail("core/ai_engine.py not found. Run this from F:\\JARVIS project.")
text = engine.read_text(encoding="utf-8-sig")
changed = False
for old, new in ENGINE_EDITS:
    if new in text:
        continue
    if text.count(old) != 1:
        fail(f"core/ai_engine.py: expected 1 match for {old[:50]!r}, found {text.count(old)}.")
    text = text.replace(old, new)
    changed = True
if changed:
    writes.append((engine, text))
else:
    print("core/ai_engine.py: already patched, skipped")

env_example = ROOT / ".env.example"
if env_example.is_file():
    current = env_example.read_text(encoding="utf-8-sig")
    if "JARVIS_AI_STRONG_MODEL" not in current:
        writes.append((env_example, current.rstrip("\n") + "\n" + ENV_LINES))
    else:
        print(".env.example: already patched, skipped")

for path, content in writes:
    shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.write_text(content, encoding="utf-8")
    print(f"patched {path.relative_to(ROOT)}")
print("Phase 17 patch finished.")
