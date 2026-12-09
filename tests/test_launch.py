from pathlib import Path

import pytest

from claude_turbo.drivers.base import DriverError
from claude_turbo.drivers.launch import open_claude, resolve_claude_exe


def _exe(folder: Path, name: str = "claude.exe") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(b"exe")
    return path


def test_newest_app_exe_wins(tmp_path: Path) -> None:
    root = tmp_path / "AnthropicClaude"
    _exe(root / "app-1.9.0")
    newest = _exe(root / "app-1.10.0")
    _exe(root / "app-1.2.0")
    _exe(root, "claude.exe")
    assert resolve_claude_exe("", root) == newest


def test_configured_path_wins_over_discovery(tmp_path: Path) -> None:
    root = tmp_path / "AnthropicClaude"
    _exe(root / "app-9.0.0")
    custom = _exe(tmp_path / "custom", "Claude.exe")
    assert resolve_claude_exe(str(custom), root) == custom


def test_missing_install_names_claude_path(tmp_path: Path) -> None:
    root = tmp_path / "AnthropicClaude"
    root.mkdir()
    _exe(root, "claude.exe")
    with pytest.raises(DriverError, match="claude_path"):
        resolve_claude_exe("", root)
    with pytest.raises(DriverError, match="claude_path"):
        resolve_claude_exe("", tmp_path / "missing")
    with pytest.raises(DriverError, match="claude_path"):
        resolve_claude_exe(str(tmp_path / "nope.exe"), root)


def test_ready_window_does_not_launch() -> None:
    launches: list[str] = []
    open_claude(
        is_ready=lambda: True,
        is_running=lambda: True,
        launch=lambda: launches.append("started"),
        timeout=60,
        poll_seconds=1,
        sleep=lambda _seconds: None,
        now=lambda: 0,
    )
    assert launches == []


def test_closed_window_launches_once_then_proceeds() -> None:
    state = {"ready": False}
    launches: list[str] = []

    def launch() -> None:
        launches.append("started")
        state["ready"] = True

    open_claude(
        is_ready=lambda: state["ready"],
        is_running=lambda: False,
        launch=launch,
        timeout=60,
        poll_seconds=1,
        sleep=lambda _seconds: None,
        now=lambda: 0,
    )
    assert launches == ["started"]


def test_open_window_waits_without_launching() -> None:
    state = {"ready": False, "sleeps": 0}
    launches: list[str] = []

    def sleep(_seconds: float) -> None:
        state["sleeps"] += 1
        if state["sleeps"] >= 2:
            state["ready"] = True

    open_claude(
        is_ready=lambda: state["ready"],
        is_running=lambda: True,
        launch=lambda: launches.append("started"),
        timeout=30,
        poll_seconds=1,
        sleep=sleep,
        now=lambda: 0,
    )
    assert launches == []
    assert state["ready"] is True


def test_window_that_never_appears_raises() -> None:
    clock = {"t": 0.0}
    launches: list[str] = []

    def sleep(seconds: float) -> None:
        clock["t"] += seconds

    with pytest.raises(DriverError, match="did not become ready"):
        open_claude(
            is_ready=lambda: False,
            is_running=lambda: False,
            launch=lambda: launches.append("started"),
            timeout=5,
            poll_seconds=1,
            sleep=sleep,
            now=lambda: clock["t"],
        )
    assert launches == ["started"]
