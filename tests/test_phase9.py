"""Phase 9 tests: multi-agent router, context prompt builder, and plugin loader."""
from core.agents import AgentRouter, build_contextual_prompt
from core.plugins import load_plugins
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ToolRegistry


def test_agent_router_selects_expected_profiles():
    router = AgentRouter()
    assert router.route("Fix this pytest traceback in git").name == "coding"
    assert router.route("Search docs and compare sources").name == "research"
    assert router.route("Draft an email pitch and translate").name == "writing"
    assert router.route("Set a reminder task for tomorrow").name == "automation"
    assert router.route("hello").name == "general"
    assert router.route("hello", preferred_agent="coding").name == "coding"


def test_build_contextual_prompt_includes_sections():
    router = AgentRouter()
    agent = router.route("python bug")
    prompt = build_contextual_prompt(
        base_prompt="Base rules.",
        agent=agent,
        memories=["Prefers concise answers"],
        open_tasks=["Ship Phase 9"],
        recent_turns=[("user", "hi"), ("assistant", "hello")],
    )
    assert "Base rules." in prompt
    assert "Coding Agent" in prompt
    assert "Prefers concise answers" in prompt
    assert "Ship Phase 9" in prompt
    assert "user: hi" in prompt


def test_plugin_loader_registers_tools_and_skips_invalid(tmp_path):
    good = tmp_path / "greet_plugin.py"
    good.write_text(
        "from security.permissions import Risk\n"
        "def register(registry):\n"
        "    registry.register('greet', 'says hi', Risk.LOW, lambda user_name='world': f'hi {user_name}')\n",
        encoding="utf-8",
    )
    bad = tmp_path / "broken_plugin.py"
    bad.write_text("VALUE = 123\n", encoding="utf-8")

    store = MemoryStore(":memory:")
    reg = ToolRegistry(AuditLog(store), EmergencyStop())
    reports = load_plugins(tmp_path, reg)

    by_name = {r.name: r for r in reports}
    assert by_name["greet_plugin"].loaded is True
    assert by_name["broken_plugin"].loaded is False
    assert reg.run("greet", user_name="Qamber") == "hi Qamber"
    store.close()