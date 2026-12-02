from pathlib import Path
import queue
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import Chat as ChatModule
from lib.ActionManager import ActionManager
from lib.VrOverlayAdjustment import VrOverlayAdjustment
from lib.actions import actions_ui


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setattr("lib.actions.actions_ui.configure_plugin_ui", MagicMock())
    for name in (
        "show_chat_message",
        "log",
        "registerProjections",
        "register_actions",
        "load_hud_color_matrix",
    ):
        monkeypatch.setattr(ChatModule, name, MagicMock())
    monkeypatch.setattr("lib.actions.actions_ui.configure_plugin_ui", MagicMock())

    chat = MagicMock()
    chat.config = {
        "commander_name": "Test Commander",
        "ptt_var": "toggle",
        "ptt_key": "Key.space",
    }
    chat.character = {"tts_speed": "1.0"}
    chat.backstory = "Test backstory"
    chat.assistant.reply_pending = False
    chat.stt = object.__new__(ChatModule.STT)
    chat.stt.continuous_listening_paused = False
    chat.stt.continuous_listening_paused_for_response = False
    chat.stt.voice_activation = None
    chat.stt.recording = False
    chat.stt.resultQueue = queue.Queue()
    chat.stt.listen_continuous = MagicMock()
    chat.stt.listen_once_start = MagicMock()
    chat.stt.listen_once_end = MagicMock()
    return chat


@pytest.mark.parametrize("start_muted", [False, True])
@pytest.mark.parametrize("mute_during_response", [False, True])
@pytest.mark.parametrize("secondary_only", [False, True])
def test_toggle_listening_preserves_manual_state_during_responses(
    chat, monkeypatch, start_muted, mute_during_response, secondary_only
):
    chat.config.update({
        "ptt_inverted_var": start_muted,
        "mute_during_response_var": mute_during_response,
    })
    if secondary_only:
        chat.config.update({"ptt_key": "", "ptt_key_secondary": "Button.x2"})

    startup_states = []
    chat.stt.listen_continuous.side_effect = lambda: startup_states.append(
        chat.stt.continuous_listening_paused
    )
    playing_states = [False, True, True, False, False, False, True, False]
    observed_states = []
    chat.tts.get_is_playing.return_value = playing_states[0]

    def tick(_duration):
        observed_states.append((
            chat.stt.continuous_listening_paused,
            chat.stt.continuous_listening_paused_for_response,
        ))
        tick_index = len(observed_states) - 1
        if tick_index in (0, 2, 4):
            on_press, on_release = chat.controller_manager.register_hotkey.call_args.args[1:]
            on_press(None)
            on_release(None)
        if len(observed_states) == len(playing_states):
            raise KeyboardInterrupt
        chat.tts.get_is_playing.return_value = playing_states[len(observed_states)]

    monkeypatch.setattr(ChatModule, "sleep", tick)

    ChatModule.Chat.run(chat)

    assert startup_states == [start_muted]
    manual_states = [
        start_muted, not start_muted, not start_muted, start_muted,
        start_muted, not start_muted, not start_muted, not start_muted,
    ]
    assert observed_states == [
        (manual_paused, mute_during_response and playing)
        for manual_paused, playing in zip(manual_states, playing_states)
    ]
    expected_key = "Button.x2" if secondary_only else "Key.space"
    assert chat.controller_manager.register_hotkey.call_args.args[0] == [expected_key]


@pytest.mark.parametrize("mode", ["push_to_mute", "wake_word"])
@pytest.mark.parametrize("secondary_only", [False, True])
@pytest.mark.parametrize("held_session", [False, True])
def test_push_to_mute_stays_muted_until_release_during_responses(
    chat, monkeypatch, mode, secondary_only, held_session
):
    chat.config.update({
        "ptt_var": mode, "wake_word_push_to_mute": True, "mute_during_response_var": True,
    })
    if secondary_only:
        chat.config.update({"ptt_key": "", "ptt_key_secondary": "Button.x2"})
    if mode == "wake_word":
        from lib.VoiceActivation import VoiceActivation
        session = VoiceActivation("Simone", 10, MagicMock(), MagicMock())
        chat.stt.voice_activation = session
        if held_session:
            session.recognize(session.begin_audio(), lambda _: "Simone, keep listening")
            session.end_audio()
            session.finish_control()
    chat.tts.get_is_playing.return_value = False
    observed_states = []
    session_states = []

    def tick(_duration):
        observed_states.append(chat.stt.continuous_listening_paused)
        on_press, on_release = chat.controller_manager.register_hotkey.call_args.args[1:]
        if len(observed_states) == 1:
            on_press(None)
            chat.tts.get_is_playing.return_value = True
        elif len(observed_states) == 2:
            chat.tts.get_is_playing.return_value = False
        elif len(observed_states) == 3:
            on_release(None)
        else:
            if mode == "wake_word":
                session._clock = lambda: 10000
                session.tick(False)
                session_states.append(session.state)
            raise KeyboardInterrupt

    monkeypatch.setattr(ChatModule, "sleep", tick)

    ChatModule.Chat.run(chat)

    assert observed_states == [False, True, True, False]
    chat.stt.listen_continuous.assert_called_once()
    expected_key = "Button.x2" if secondary_only else "Key.space"
    assert chat.controller_manager.register_hotkey.call_args.args[0] == [expected_key]
    if mode == "wake_word":
        assert session_states == ["active" if held_session else "standby"]


@pytest.mark.parametrize("enabled", [None, False, True])
def test_name_triggered_mute_requires_opt_in_and_hotkey(chat, monkeypatch, enabled):
    chat.config["ptt_var"] = "wake_word"
    if enabled is not None:
        chat.config["wake_word_push_to_mute"] = enabled
    if enabled:
        chat.config["ptt_key"] = ""
    monkeypatch.setattr(ChatModule, "sleep", MagicMock(side_effect=KeyboardInterrupt))

    ChatModule.Chat.run(chat)

    chat.stt.listen_continuous.assert_called_once()
    chat.controller_manager.register_hotkey.assert_not_called()


@pytest.fixture
def adjusting_chat(monkeypatch):
    instance = ChatModule.Chat.__new__(ChatModule.Chat)
    instance.config = {
        "overlay_mode": "vr-full", "overlay_vr_full_layout": "panels", "ui_actions_var": True,
        "allowed_actions": {"setUIPanelGrid": True, "confirmUIPanelLayout": True},
    }
    instance.character = {"first_name": "Simone"}
    instance.stt = SimpleNamespace(voice_activation=None)
    instance.tts = MagicMock()
    instance.event_manager = MagicMock()
    instance.event_manager.get_current_state.return_value = ([], {})
    instance._reply_vr_adjustment = MagicMock()
    instance.assistant = MagicMock()
    instance.vr_adjustment = VrOverlayAdjustment(
        get_config=lambda: instance.config, save=MagicMock(), emit=MagicMock(),
        reply=instance._reply_vr_adjustment, recenter=MagicMock(),
        busy=lambda: False, assistant_name="Simone",
    )
    instance.vr_adjustment.active = True
    instance.vr_adjustment.french = True
    instance.action_manager = ActionManager.__new__(ActionManager)
    instance.action_manager.actions = {}
    instance.action_manager.set_allowed_actions(instance.config["allowed_actions"])
    for name, method in [
        ("setUIPanelGrid", actions_ui.set_ui_panel_grid),
        ("confirmUIPanelLayout", actions_ui.confirm_ui_panel_layout),
    ]:
        instance.action_manager.registerAction(name, "", {"type": "object", "properties": {}},
            method, action_type="ui", permission=name)
    monkeypatch.setattr(actions_ui, "get_config", lambda: instance.config)
    monkeypatch.setattr(actions_ui, "_pending_panel_message", None)
    monkeypatch.setattr(actions_ui, "save_settings", MagicMock())

    def acknowledge(message):
        actions_ui.handle_ui_panel_result({"request_id": message["panel_request_id"], "success": True})

    monkeypatch.setattr(actions_ui, "send_message", MagicMock(side_effect=acknowledge))
    monkeypatch.setattr(ChatModule, "show_chat_message", MagicMock())
    return instance


@pytest.mark.parametrize("source", ["voice", "text"])
@pytest.mark.parametrize("command", [
    "Je veux une grille de 5 par 4.",
    "Je veux une grille de 5 x 4.",
    "Je veux cinq colonnes et quatre lignes.",
])
def test_adjustment_executes_grid_requests_without_queueing_a_conversation(adjusting_chat, source, command):
    if source == "voice":
        adjusting_chat._handle_stt_result(SimpleNamespace(text=command, voice_input=None))
    else:
        adjusting_chat.submit_input(command)
    message = actions_ui.send_message.call_args.args[0]
    assert message["panel"] == {"operation": "grid", "columns": 5, "rows": 4}
    actions_ui.save_settings.assert_called_once_with({
        "overlay_vr_panel_grid_columns": 5, "overlay_vr_panel_grid_rows": 4,
    })
    adjusting_chat._reply_vr_adjustment.assert_called_once_with(
        "VR panel grid set to 5 columns and 4 rows.", False,
    )
    adjusting_chat.event_manager.add_conversation_event.assert_not_called()
    adjusting_chat.assistant.reply.assert_not_called()
    assert adjusting_chat.vr_adjustment.active


@pytest.mark.parametrize("disable", ["ui_actions_var", "permission"])
def test_adjustment_does_not_execute_disabled_grid_actions(adjusting_chat, disable):
    if disable == "permission":
        adjusting_chat.config["allowed_actions"]["setUIPanelGrid"] = False
    else:
        adjusting_chat.config[disable] = False
    adjusting_chat.submit_input("Je veux une grille de 5 par 4.")
    actions_ui.send_message.assert_not_called()
    assert adjusting_chat._reply_vr_adjustment.call_args.args[1] is True
    adjusting_chat.event_manager.add_conversation_event.assert_not_called()


def test_adjustment_preserves_grid_confirmation_and_reports_action_errors(adjusting_chat):
    def conflict(message):
        actions_ui.handle_ui_panel_result({
            "request_id": message["panel_request_id"], "success": False,
            "confirmation_required": True, "error": "Cells are occupied.",
        })
    actions_ui.send_message.side_effect = conflict
    adjusting_chat.submit_input("Je veux une grille de 5 par 4.")
    actions_ui.save_settings.assert_not_called()
    assert "Nothing moved." in adjusting_chat._reply_vr_adjustment.call_args.args[0]
    actions_ui.send_message.side_effect = lambda message: actions_ui.handle_ui_panel_result({
        "request_id": message["panel_request_id"], "success": True,
    })
    adjusting_chat.submit_input("confirme le deplacement des panneaux")
    assert actions_ui.send_message.call_args.args[0]["allow_relocation"] is True
    actions_ui.save_settings.assert_called_once()
    adjusting_chat.submit_input("confirme le deplacement des panneaux")
    message, error = adjusting_chat._reply_vr_adjustment.call_args.args
    assert error and "No current panel movement" in message


def test_typed_grid_command_does_not_block_the_ui_result_reader(adjusting_chat, monkeypatch):
    import json
    import threading

    sent = threading.Event()
    actions_ui.send_message.side_effect = lambda message: sent.set()
    replied = threading.Event()
    adjusting_chat._reply_vr_adjustment.side_effect = lambda *args: replied.set()
    monkeypatch.setattr(actions_ui, "_section_timeout", 5)
    monkeypatch.setattr(ChatModule, "emit_message", MagicMock())
    monkeypatch.setattr(ChatModule, "config", {}, raising=False)

    class Stdin:
        def __init__(self):
            self.lines = iter([lambda: {"type": "submit_input", "input": "Je veux une grille de 5 par 4."}, self.result])

        def result(self):
            assert sent.wait(2), "the typed command never reached the UI"
            request_id = actions_ui.send_message.call_args.args[0]["panel_request_id"]
            return {"type": "ui_panel_result", "request_id": request_id, "success": True}

        def readline(self):
            line = next(self.lines, None)
            if line is None:
                assert replied.wait(2), "the UI result was not delivered to the waiting command"
                raise EOFError
            return json.dumps(line()) + "\n"

    monkeypatch.setattr(ChatModule.sys, "stdin", Stdin())
    with pytest.raises(EOFError):
        ChatModule.read_stdin(adjusting_chat)
    adjusting_chat._reply_vr_adjustment.assert_called_once_with("VR panel grid set to 5 columns and 4 rows.", False)


@pytest.mark.parametrize("source", ["voice", "text"])
def test_adjustment_shows_each_command_before_its_reply(adjusting_chat, source):
    # The chat once showed "Commande non reconnue" above the command it answered, so it looked like the previous reply.
    reply = ChatModule.Chat._reply_vr_adjustment.__get__(adjusting_chat)
    adjusting_chat._reply_vr_adjustment = adjusting_chat.vr_adjustment.reply = reply
    adjusting_chat.ttsModel = None
    for command in ("Je veux une grille de 5 par 4.", "Fais un tonneau."):
        if source == "voice":
            adjusting_chat._handle_stt_result(SimpleNamespace(text=command, voice_input=None))
        else:
            adjusting_chat.submit_input(command)
    shown = [(call.args[0], call.args[1][:25]) for call in ChatModule.show_chat_message.call_args_list]
    assert shown == [
        ("cmdr", "Je veux une grille de 5 p"), ("covas", "VR panel grid set to 5 co"),
        ("cmdr", "Fais un tonneau."), ("error", "Commande non reconnue\u00a0: \u00ab"),
    ]
