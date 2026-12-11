"""Decide when to start Claude Desktop. No Windows UI calls, so tests can run anywhere."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from claude_turbo.drivers.base import DriverError

START_TIMEOUT_SECONDS = 60.0

NOT_FOUND = (
    "Claude Desktop was not found. Set claude_path in config.toml to Claude.exe."
)
NOT_READY = (
    "Claude Desktop did not become ready. "
    "Set claude_path in config.toml if Claude is installed somewhere else."
)


def choose_store_aumid(app_ids: list[str]) -> str:
    """App user model id for the Microsoft Store Claude package, or empty."""
    for app_id in app_ids:
        if app_id.lower().startswith("anthropicpbc.claude_"):
            return app_id
    return ""


def store_launch_args(aumid: str, explorer: str = "explorer.exe") -> list[str]:
    return [explorer, f"shell:AppsFolder\\{aumid}"]


def resolve_claude_exe(configured: str, install_root: Path) -> Path:
    """Use claude_path when it is set. Otherwise the newest app-*\\claude.exe.

    The Squirrel stub at AnthropicClaude\\claude.exe is ignored. It crashes
    when started with no arguments. The real app lives in an app-* folder.
    """
    chosen = configured.strip()
    if chosen:
        path = Path(chosen)
        if not path.is_file():
            raise DriverError(f"claude_path was not found: {path}. {NOT_FOUND}")
        return path

    found = _versioned_executables(install_root)
    if not found:
        raise DriverError(NOT_FOUND)
    return max(found, key=lambda path: _version_key(path.parent.name))


def open_claude(
    *,
    is_ready: Callable[[], bool],
    is_running: Callable[[], bool],
    launch: Callable[[], None],
    timeout: float,
    poll_seconds: float,
    sleep: Callable[[float], None] | None = None,
    now: Callable[[], float] | None = None,
) -> None:
    """Start Claude only when its window is closed, then wait for the composer."""
    import time

    if sleep is None:
        sleep = time.sleep
    if now is None:
        now = time.monotonic

    if is_ready():
        return
    if not is_running():
        launch()
    deadline = now() + timeout
    while True:
        if is_ready():
            return
        remaining = deadline - now()
        if remaining <= 0:
            raise DriverError(NOT_READY)
        pause = min(poll_seconds, remaining) if poll_seconds > 0 else remaining
        sleep(pause)


def _versioned_executables(install_root: Path) -> list[Path]:
    if not install_root.is_dir():
        return []
    found: list[Path] = []
    for child in install_root.iterdir():
        if not child.is_dir() or not child.name.lower().startswith("app-"):
            continue
        for entry in child.iterdir():
            if entry.is_file() and entry.name.lower() == "claude.exe":
                found.append(entry)
                break
    return found


def _version_key(folder_name: str) -> tuple[int, ...]:
    label = folder_name[4:] if folder_name.lower().startswith("app-") else folder_name
    parts: list[int] = []
    for piece in label.split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(-1)
    return tuple(parts)
