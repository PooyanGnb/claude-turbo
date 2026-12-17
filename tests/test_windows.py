import os
import sys

import pytest

from claude_turbo.drivers import build_driver
from claude_turbo.drivers.base import DriverError
from claude_turbo.drivers.windows import (
    WindowsDriver,
    _find_new_chat,
    _is_claude_exe,
    _model_option_matches,
    _name_is_new_chat,
    _name_is_show_sidebar,
    _prepend_dll_path,
    model_already_selected,
    model_menu_keystrokes,
    next_stable_count,
    polls_until_reply,
    reply_is_busy,
    reply_is_settled,
)


def test_sonnet_is_selected_when_the_picker_shows_opus() -> None:
    assert model_already_selected("Model: Opus 5.5 Medium", "Sonnet 5.5") is False
    assert model_already_selected("Opus 5.5 Medium", "Sonnet 5.5") is False
    assert model_already_selected("Model: Sonnet 5.5 Medium", "Sonnet 5.5") is True
    assert model_already_selected("Sonnet 5.5 Medium", "Sonnet 5.5") is True
    assert _model_option_matches("Sonnet 5.5", "Sonnet 5.5")
    assert _model_option_matches("Sonnet 5.5\nMost efficient for simpler tasks", "Sonnet 5.5")
    assert _model_option_matches("Sonnet 5.5 Most efficient for simpler tasks", "Sonnet 5.5")
    assert not _model_option_matches("Sonnet 5.5 Medium", "Sonnet 5.5")
    assert not _model_option_matches("Model: Sonnet 5.5", "Sonnet 5.5")
    assert not _model_option_matches("Opus 5.5 Medium", "Sonnet 5.5")
    assert not _model_option_matches("Haiku 5.5", "Sonnet 5.5")
    assert not _model_option_matches("Medium", "Sonnet 5.5")
    assert model_menu_keystrokes("Model: Opus 5.5 Medium", "Sonnet 5.5") == "{DOWN}{ENTER}"
    assert model_menu_keystrokes("Haiku 5.5", "Sonnet 5.5") == "{UP}{ENTER}"
    assert model_menu_keystrokes("Fable 5.2", "Sonnet 5.5") == "{DOWN}{DOWN}{ENTER}"


def test_dll_folder_is_prepended_once() -> None:
    folder = "/venv/pywin32_system32"
    once = _prepend_dll_path("/usr/bin", folder)
    twice = _prepend_dll_path(once, folder)
    assert twice == once
    assert once.split(os.pathsep).count(folder) == 1


def test_stable_count_waits_for_unchanged_text() -> None:
    assert next_stable_count("old", "old", "old", 0) == 0
    assert next_stable_count("old", "old", "old\nreply", 0) == 0
    assert next_stable_count("old", "old\nreply", "old\nreply", 0) == 1
    assert next_stable_count("old", "old\nreply", "old\nreply", 1) == 2
    assert next_stable_count("old", "old\nreply", "old\nreply more", 1) == 0
    assert next_stable_count("old", "prompt\nClaude is responding", "prompt\nClaude is responding", 1, busy=True) == 0


def test_reply_stays_busy_until_claude_responded() -> None:
    running = "Do this whole check now in Chrome.\nClaude is responding"
    assert reply_is_busy(running)
    assert not reply_is_settled("", running)
    done = "Do this whole check now in Chrome.\nClaude responded: {\"board\":\"Hünersdorff\"}"
    assert not reply_is_busy(done)
    assert reply_is_settled("", done)
    assert not reply_is_settled("Claude responded: old", "Claude responded: old\nClaude is responding")
    assert polls_until_reply(True, 2) == 2
    assert polls_until_reply(False, 2) == 30


def test_claude_exe_name() -> None:
    assert _is_claude_exe(r"C:\Users\rezad\AppData\Local\AnthropicClaude\app-1.0.0\claude.exe")
    assert _is_claude_exe(r"C:\Program Files\Claude\Claude.exe")
    assert not _is_claude_exe(r"C:\Windows\System32\notepad.exe")


class _Node:
    def __init__(self, name: str, kind: str, children: list | None = None) -> None:
        self._name = name
        self._children = children or []
        self.element_info = type("Info", (), {"control_type": kind})()

    def window_text(self) -> str:
        return self._name

    def children(self) -> list:
        return list(self._children)


def test_new_chat_label() -> None:
    assert _name_is_new_chat("New chat")
    assert _name_is_new_chat("+ New chat")
    assert _name_is_new_chat("New task")
    assert not _name_is_new_chat("Pong test")
    assert not _name_is_new_chat("Claude responded: pong")
    assert _name_is_show_sidebar("Show sidebar")
    assert not _name_is_show_sidebar("Hide sidebar")


def test_new_chat_hyperlink_is_found_before_a_long_transcript() -> None:
    messages = [_Node(f"message {index}", "Group") for index in range(600)]
    document = _Node("chat", "Document", messages)
    link = _Node("New chat", "Hyperlink")
    toolbar = _Node("toolbar", "Pane", [_Node("Back", "Button"), link])
    window = _Node("Claude", "Window", [document, toolbar])
    assert _find_new_chat(window, limit=500) is link


def test_new_chat_is_found_beside_a_long_transcript_inside_the_document() -> None:
    messages = [_Node(f"message {index}", "Group") for index in range(600)]
    transcript = _Node("transcript", "Group", messages)
    link = _Node("New chat", "Hyperlink")
    sidebar = _Node("sidebar", "Group", [link])
    document = _Node("chat", "Document", [transcript, sidebar])
    window = _Node("Claude", "Window", [document])
    assert _find_new_chat(window, limit=80) is link


def test_windows_driver_refuses_other_platforms() -> None:
    if sys.platform == "win32":
        pytest.skip("this check is for development machines")
    with pytest.raises(DriverError, match="only runs on Windows"):
        build_driver("windows")
    with pytest.raises(DriverError, match="only runs on Windows"):
        WindowsDriver().submit("hello")
