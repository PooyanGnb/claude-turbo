"""Drive Claude Desktop with Windows UI Automation.

If the window is closed, ensure_ready starts the installed app and waits
until the composer is ready.

Selectors and the reply heuristic are the part to correct on the laptop.
See docs/questions.md, question 12. This module imports pywinauto only when
a method runs on Windows.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from claude_turbo.drivers.base import Driver, DriverError
from claude_turbo.drivers.launch import START_TIMEOUT_SECONDS, open_claude, resolve_claude_exe

WINDOW_TITLE_RE = ".*Claude.*"
COMPOSER_TYPES = ("Edit", "Document")


def _import_desktop():
    """Import pywinauto after pointing Windows at the virtualenv's pywin32 DLLs."""
    site = Path(sys.prefix) / "Lib" / "site-packages"
    for folder in (site / "pywin32_system32", site / "win32"):
        if not folder.is_dir():
            continue
        try:
            os.add_dll_directory(str(folder))
        except (AttributeError, OSError, FileNotFoundError):
            pass
        os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
    try:
        from pywinauto import Desktop
    except ImportError as exc:
        raise DriverError(
            "pywinauto could not load its Windows libraries. "
            "Copy .venv\\Lib\\site-packages\\pywin32_system32\\*.dll "
            "to .venv\\Scripts\\ and start the server again. "
            f"Detail: {exc}"
        ) from exc
    return Desktop


def _name_is_new_chat(name: str) -> bool:
    cleaned = " ".join(name.replace("+", " ").split()).casefold()
    return cleaned in {"new chat", "new task"}


def _find_new_chat(window, limit: int = 500):
    """Breadth-first search so a deep Electron tree cannot stall the job."""
    queue = [window]
    seen = 0
    while queue and seen < limit:
        current = queue.pop(0)
        try:
            children = current.children()
        except Exception:
            continue
        for child in children:
            seen += 1
            queue.append(child)
            try:
                name = child.window_text() or ""
            except Exception:
                continue
            if _name_is_new_chat(name):
                return child
            if seen >= limit:
                break
    return None


def next_stable_count(before: str, previous: str, current: str, stable_count: int) -> int:
    """Count consecutive reads that differ from the pre-submit text and match each other."""
    if current.strip() and current != before and current == previous:
        return stable_count + 1
    return 0


class WindowsDriver(Driver):
    def __init__(
        self,
        poll_seconds: float = 1.0,
        stable_polls: int = 2,
        claude_path: str = "",
        start_timeout: float = START_TIMEOUT_SECONDS,
    ) -> None:
        self.poll_seconds = poll_seconds
        self.stable_polls = stable_polls
        self.claude_path = claude_path
        self.start_timeout = start_timeout
        self._before = ""

    def ensure_ready(self) -> None:
        self._require_windows()
        open_claude(
            is_ready=self._composer_ready,
            is_running=self._window_exists,
            launch=self._launch_claude,
            timeout=self.start_timeout,
            poll_seconds=self.poll_seconds,
        )

    def submit(self, prompt: str, *, chat: str = "new") -> None:
        self._require_windows()
        window = self._window()
        if chat == "new":
            self._start_new_chat(window)
            window = self._window()
        elif chat != "continue":
            raise DriverError("chat must be 'new' or 'continue'")
        self._before = self._read(window)
        self._focus_composer(window)
        _set_clipboard(prompt)
        try:
            window.type_keys("^a", set_foreground=True)
            window.type_keys("^v", set_foreground=True)
            window.type_keys("{ENTER}", set_foreground=True)
        except Exception as exc:
            raise DriverError(f"could not paste the prompt into Claude Desktop: {exc}") from exc

    def wait_for_reply(self, timeout: float) -> str:
        self._require_windows()
        deadline = time.monotonic() + timeout
        previous = self._before
        stable = 0
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            time.sleep(min(self.poll_seconds, remaining))
            current = self._read(self._window())
            stable = next_stable_count(self._before, previous, current, stable)
            previous = current
            if stable >= self.stable_polls:
                return current
        raise DriverError("timed out waiting for Claude reply; the window text did not change")

    def _require_windows(self) -> None:
        if sys.platform != "win32":
            raise DriverError("windows driver only runs on Windows")

    def _window(self, timeout: float = 5):
        Desktop = _import_desktop()
        try:
            window = Desktop(backend="uia").window(title_re=WINDOW_TITLE_RE)
            window.wait("exists ready", timeout=timeout)
        except Exception as exc:
            raise DriverError("Claude Desktop window not found") from exc
        return window

    def _window_exists(self) -> bool:
        try:
            self._window(timeout=1)
        except DriverError:
            return False
        return True

    def _composer_ready(self) -> bool:
        try:
            window = self._window(timeout=1)
        except DriverError:
            return False
        return _has_composer(window)

    def _launch_claude(self) -> None:
        local = os.environ.get("LOCALAPPDATA", "")
        root = Path(local) / "AnthropicClaude" if local else Path("AnthropicClaude")
        exe = resolve_claude_exe(self.claude_path, root)
        self._start_process(exe)

    def _start_process(self, exe: Path) -> None:
        flags = 0
        flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            subprocess.Popen(
                [str(exe)],
                cwd=str(exe.parent),
                close_fds=True,
                creationflags=flags,
            )
        except OSError as exc:
            raise DriverError(f"could not start Claude Desktop: {exc}") from exc

    def _start_new_chat(self, window) -> None:
        target = _find_new_chat(window)
        if target is None:
            raise DriverError("could not start a new Claude chat")
        target.click_input()
        time.sleep(0.4)

    def _focus_composer(self, window) -> None:
        window.set_focus()
        for control_type in COMPOSER_TYPES:
            matches = window.descendants(control_type=control_type)
            if matches:
                target = matches[-1]
                target.set_focus()
                target.click_input()
                return
        window.click_input()

    def _read(self, window) -> str:
        try:
            parts = []
            for element in window.descendants(control_type="Text"):
                text = element.window_text()
                if text:
                    parts.append(text)
            return "\n".join(parts)
        except Exception as exc:
            raise DriverError(f"could not read Claude Desktop: {exc}") from exc


def _has_composer(window) -> bool:
    """True when an Edit or Document control exists. Does not click or focus."""
    for control_type in COMPOSER_TYPES:
        try:
            if window.descendants(control_type=control_type):
                return True
        except Exception:
            continue
    return False


def _set_clipboard(text: str) -> None:
    try:
        import win32clipboard
    except ImportError:
        _set_clipboard_ctypes(text)
        return
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def _set_clipboard_ctypes(text: str) -> None:
    import ctypes

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    if not user32.OpenClipboard(None):
        raise DriverError("could not open the clipboard")
    try:
        user32.EmptyClipboard()
        data = ctypes.create_unicode_buffer(text)
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, ctypes.sizeof(data))
        if not handle:
            raise DriverError("could not allocate clipboard memory")
        locked = kernel32.GlobalLock(handle)
        if not locked:
            kernel32.GlobalFree(handle)
            raise DriverError("could not lock clipboard memory")
        ctypes.memmove(locked, ctypes.addressof(data), ctypes.sizeof(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise DriverError("could not set the clipboard")
    finally:
        user32.CloseClipboard()
