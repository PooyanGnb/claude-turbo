"""Drive the open Claude Desktop window with Windows UI Automation.

Selectors and the reply heuristic are the part to correct on the laptop.
See docs/questions.md, question 12. This module imports pywinauto only when
a method runs on Windows.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from claude_turbo.drivers.base import Driver, DriverError

WINDOW_TITLE_RE = ".*Claude.*"
NEW_CHAT_TITLES = ("New chat", "New task")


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


def next_stable_count(before: str, previous: str, current: str, stable_count: int) -> int:
    """Count consecutive reads that differ from the pre-submit text and match each other."""
    if current.strip() and current != before and current == previous:
        return stable_count + 1
    return 0


class WindowsDriver(Driver):
    def __init__(self, poll_seconds: float = 1.0, stable_polls: int = 2) -> None:
        self.poll_seconds = poll_seconds
        self.stable_polls = stable_polls
        self._before = ""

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

    def _window(self):
        Desktop = _import_desktop()
        try:
            window = Desktop(backend="uia").window(title_re=WINDOW_TITLE_RE)
            window.wait("exists ready", timeout=5)
        except Exception as exc:
            raise DriverError("Claude Desktop window not found") from exc
        return window

    def _start_new_chat(self, window) -> None:
        for title in NEW_CHAT_TITLES:
            try:
                button = window.child_window(title=title, control_type="Button")
                if button.exists(timeout=1):
                    button.click_input()
                    return
            except Exception:
                continue
        raise DriverError("could not start a new Claude chat")

    def _focus_composer(self, window) -> None:
        window.set_focus()
        for control_type in ("Edit", "Document"):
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
