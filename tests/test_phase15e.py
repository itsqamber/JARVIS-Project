"""Phase 15E tests."""
import ast
from pathlib import Path
from main import build_parser
from tools.repo_audit import audit
ROOT = Path(__file__).resolve().parent.parent
def test_web_flag_exists():
    assert build_parser().parse_args(["--web"]).web is True
def test_hud_is_wired_and_parses():
    text = (ROOT / "interface" / "jarvis_hud.py").read_text(encoding="utf-8-sig")
    ast.parse(text)
    for marker in ("PowerMode(", "HandsFreeListener(", "UploadManager(", "def on_ai_reply", "def _toggle_listen"):
        assert marker in text
    assert "\u00f0\u0178" not in text and "\u00e2\u20ac" not in text  # no broken emoji text
def test_audit_accepts_files_with_bom(tmp_path):
    (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbfprint('hi')\n")
    assert audit(tmp_path) == []
