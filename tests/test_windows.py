import sys

import pytest

from claude_turbo.drivers import build_driver
from claude_turbo.drivers.base import DriverError
from claude_turbo.drivers.windows import (
    WindowsDriver,
    _is_claude_exe,
    _name_is_new_chat,
    next_stable_count,
)


def test_stable_count_waits_for_unchanged_text() -> None:
    assert next_stable_count("old", "old", "old", 0) == 0
    assert next_stable_count("old", "old", "old\nreply", 0) == 0
    assert next_stable_count("old", "old\nreply", "old\nreply", 0) == 1
    assert next_stable_count("old", "old\nreply", "old\nreply", 1) == 2
    assert next_stable_count("old", "old\nreply", "old\nreply more", 1) == 0


def test_claude_exe_name() -> None:
    assert _is_claude_exe(r"C:\Users\rezad\AppData\Local\AnthropicClaude\app-1.0.0\claude.exe")
    assert _is_claude_exe(r"C:\Program Files\Claude\Claude.exe")
    assert not _is_claude_exe(r"C:\Windows\System32\notepad.exe")


def test_new_chat_label() -> None:
    assert _name_is_new_chat("New chat")
    assert _name_is_new_chat("+ New chat")
    assert _name_is_new_chat("New task")
    assert not _name_is_new_chat("Pong test")
    assert not _name_is_new_chat("Claude responded: pong")


def test_windows_driver_refuses_other_platforms() -> None:
    if sys.platform == "win32":
        pytest.skip("this check is for development machines")
    with pytest.raises(DriverError, match="only runs on Windows"):
        build_driver("windows")
    with pytest.raises(DriverError, match="only runs on Windows"):
        WindowsDriver().submit("hello")
