from pathlib import Path
import sys
import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.lib.actions import actions_genui


class FakeGenUIManager:
    def generate(self, instruction: str | None, projected_states: dict, undo: bool = False):
        yield {"status": "generating", "instruction": instruction}
        yield {
            "status": "started",
            "instruction": instruction,
            "internal_tool_call_id": "internal_call_1",
            "internal_tool_name": "read",
        }
        return "UI updated successfully."


def consume_generator(generator):
    values = []
    while True:
        try:
            values.append(next(generator))
        except StopIteration as stop:
            return values, stop.value


def test_generate_ui_action_yields_processing_events(monkeypatch) -> None:
    monkeypatch.setattr(actions_genui, "_genui_manager", FakeGenUIManager())

    updates, final_result = consume_generator(actions_genui._generate_ui_action(
        {"instruction": "show cargo"},
        {},
    ))

    assert updates == [
        {"status": "generating", "instruction": "show cargo"},
        {
            "status": "started",
            "instruction": "show cargo",
            "internal_tool_call_id": "internal_call_1",
            "internal_tool_name": "read",
        },
    ]
    assert final_result == "UI updated successfully."

def test_generation_tells_the_agent_about_the_vr_panel_layout(monkeypatch) -> None:
    captured: dict = {}

    def fake_generate_ui_code(**kwargs):
        captured.update(kwargs)
        yield {"status": "generating"}
        return "code", "<div></div>"

    monkeypatch.setattr(actions_genui, "CodeStore", lambda name: object())
    monkeypatch.setattr(actions_genui, "generate_ui_code", fake_generate_ui_code)
    monkeypatch.setattr(actions_genui, "send_message", lambda message: None)
    manager = actions_genui.GenUIManager(llm_model=object())
    config = {"overlay_mode": "vr-full", "overlay_vr_full_layout": "panels"}
    manager.get_config = lambda: config

    with pytest.raises(ValueError, match='GenUI is disabled'):
        consume_generator(manager.generate("show fuel", {}))
    assert not captured

    config["overlay_vr_full_layout"] = "window"
    consume_generator(manager.generate("show fuel", {}))
    context = captured["display_context"]
    assert "VR headset" in context

    config["overlay_mode"] = "desktop"
    consume_generator(manager.generate("show fuel", {}))
    assert captured["display_context"] is None


def test_agent_and_reviewer_receive_the_display_context(monkeypatch) -> None:
    from src.lib import GenUI

    monkeypatch.setattr(GenUI, "GenUIValidator", lambda: None)
    prompts: list[str] = []

    def fake_call_llm(messages, tools=None):
        prompts.append(messages[-1]["content"])
        return "done", None

    agent = GenUI.GenUIAgent(llm_model=object())
    agent._call_llm = fake_call_llm
    agent.max_retries = 1
    try:
        consume_generator(agent.iterate_genui("", {}, "show fuel", display_context="VR panel in the center"))
    except RuntimeError:
        pass
    assert "DISPLAY CONTEXT:\nVR panel in the center" in prompts[0]

    agent._review_output("show fuel", "code", "<div></div>", {})
    assert "## Display Context\nVR panel in the center" in prompts[-1]


def test_genui_tool_is_unavailable_only_in_vr_panels_mode(monkeypatch) -> None:
    monkeypatch.setattr(actions_genui, '_genui_manager', None)
    predicate = None
    class Actions:
        def registerAction(self, *args, **kwargs):
            nonlocal predicate
            predicate = kwargs['is_enabled']
    monkeypatch.setattr(actions_genui, 'CodeStore', lambda name: object())
    monkeypatch.setattr(actions_genui.GenUIManager, 'init', lambda self: None)
    actions_genui.register_genui_actions(Actions(), None, None, None)
    manager = actions_genui.get_genui_manager()
    config = {'overlay_mode': 'vr-full', 'overlay_vr_full_layout': 'panels'}
    manager.get_config = lambda: config
    assert predicate() is False
    config['overlay_vr_full_layout'] = 'window'
    assert predicate() is True
    config['overlay_mode'] = 'desktop'
    assert predicate() is True