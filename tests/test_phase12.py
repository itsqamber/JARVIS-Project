"""Phase 12 smoke test: verify HUD module imports cleanly without launching a GUI."""
import interface.jarvis_hud as hud


def test_jarvis_hud_module_has_entrypoint():
    assert callable(hud.run_hud)