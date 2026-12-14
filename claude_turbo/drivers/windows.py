"""Drive Claude Desktop with Windows UI Automation.

If the window is closed, ensure_ready starts the installed app and waits
until the composer is ready.

Selectors and the reply heuristic are the part to correct on the laptop.
See docs/questions.md, question 12. This module imports pywinauto only when
a method runs on Windows.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from claude_turbo.drivers.base import Driver, DriverError
from claude_turbo.drivers.chrome_tabs import (
    ChromeTabSession,
    apply_chrome_cleanup,
    next_close_title,
)
from claude_turbo.drivers.launch import (
    NOT_FOUND,
    START_TIMEOUT_SECONDS,
    choose_store_aumid,
    open_claude,
    resolve_claude_exe,
    store_launch_args,
)

log = logging.getLogger("claude_turbo.windows")

WINDOW_TITLE_RE = ".*Claude.*"
COMPOSER_TYPES = ("Edit", "Document")
CHROME_TITLE_SUFFIXES = (" - Google Chrome", " - Chrome")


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


def _is_claude_exe(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return name.casefold() == "claude.exe"


def _is_chrome_exe(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return name.casefold() == "chrome.exe"


def _clean_chrome_title(title: str) -> str:
    cleaned = " ".join(title.split())
    for suffix in CHROME_TITLE_SUFFIXES:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    return cleaned


def _is_tab_close_name(name: str) -> bool:
    """True for the tab close control in English or German Chrome."""
    words = set(_clean_chrome_title(name).casefold().split())
    return bool(words & {"close", "schließen", "schliessen"})


def _is_group_delete_prompt(text: str) -> bool:
    """Chrome asks this before deleting a synced tab group from every device."""
    folded = _clean_chrome_title(text).casefold()
    return "delete group" in folded or "gruppe löschen" in folded or "gruppe loschen" in folded


def _is_remove_from_group_name(name: str) -> bool:
    folded = _clean_chrome_title(name).casefold()
    if "löschen" in folded or "loschen" in folded or "delete group" in folded:
        return False
    return (
        "remove from group" in folded
        or "aus gruppe entfernen" in folded
        or "aus der gruppe entfernen" in folded
        or ("gruppe" in folded and "entfernen" in folded)
    )


def _window_title(element) -> str:
    try:
        return element.window_text() or ""
    except Exception:
        return ""


def _chrome_windows(desktop) -> list:
    try:
        windows = desktop.windows()
    except Exception:
        return []
    found = []
    for window in windows:
        try:
            pid = window.element_info.process_id
        except Exception:
            continue
        if _is_chrome_exe(_process_image(pid)):
            found.append(window)
    return found


def _open_tab_count(window, title: str) -> int:
    return sum(
        1
        for item in _tab_items(window)
        if _clean_chrome_title(_window_title(item)) == title
    )


def _tab_items(window, limit: int = 300) -> list:
    try:
        tabs = window.descendants(control_type="TabItem")
    except Exception:
        return []
    return list(tabs)[:limit]


def _restore_window(window) -> None:
    try:
        if window.is_minimized():
            window.restore()
    except Exception:
        return


def _is_dialog_cancel_name(name: str) -> bool:
    cleaned = " ".join(name.replace("&", " ").split()).casefold()
    return cleaned in {"abbrechen", "cancel"}


def _is_group_delete_button(name: str) -> bool:
    """The confirm button. Clicking it deletes the group from every signed-in device."""
    cleaned = " ".join(name.split()).casefold()
    return cleaned in {"gruppe löschen", "gruppe loschen", "delete group"}


def _safe_children(element, limit: int = 40) -> list:
    try:
        children = list(element.children())
    except Exception:
        return []
    if len(children) > limit:
        return []
    return children


def _find_cancel_within(root, depth: int = 3):
    queue = [(root, 0)]
    while queue:
        node, level = queue.pop(0)
        if level > 0 and _is_dialog_cancel_name(_window_title(node)):
            return node
        if level >= depth:
            continue
        for child in _safe_children(node):
            queue.append((child, level + 1))
    return None


def _cancel_near(element, levels: int = 6):
    """The Abbrechen button in this dialog. Never the Gruppe löschen button."""
    current = element
    for _ in range(levels):
        found = _find_cancel_within(current)
        if found is not None:
            return found
        try:
            parent = current.parent()
        except Exception:
            return None
        if parent is None:
            return None
        current = parent
    return None


def _group_delete_prompts(window) -> list:
    found = []
    if _is_group_delete_prompt(_window_title(window)):
        found.append(window)
    try:
        matches = window.descendants(
            title_re=".*(Gruppe löschen|Gruppe loschen|Delete group).*"
        )
    except Exception:
        return found
    for element in matches:
        if _is_group_delete_prompt(_window_title(element)):
            found.append(element)
    found.sort(key=lambda item: len(_window_title(item)))
    return found


def _dismiss_group_delete_dialog(windows) -> bool:
    """Click Abbrechen. Do not click Gruppe löschen."""
    dismissed = False
    for window in windows:
        prompts = _group_delete_prompts(window)
        if not prompts:
            continue
        cancel = None
        for prompt in prompts:
            cancel = _cancel_near(prompt)
            if cancel is not None:
                break
        try:
            if cancel is not None:
                cancel.click_input()
            else:
                exact = [item for item in prompts if _is_group_delete_button(_window_title(item))]
                if not exact:
                    continue
                exact[0].parent().type_keys("{ESC}")
        except Exception:
            log.warning("could not dismiss the Chrome delete-group dialog", exc_info=True)
            continue
        log.info("dismissed the Chrome delete-group dialog")
        dismissed = True
        time.sleep(0.3)
    return dismissed


def _tap_escape() -> None:
    """Escape cancels the dialog. Enter would confirm Gruppe löschen."""
    try:
        import win32api
        import win32con
    except ImportError:
        return
    win32api.keybd_event(win32con.VK_ESCAPE, 0, 0, 0)
    win32api.keybd_event(win32con.VK_ESCAPE, 0, win32con.KEYEVENTF_KEYUP, 0)


def _send_escape(window) -> None:
    _tap_escape()
    try:
        window.set_focus()
    except Exception:
        pass
    try:
        window.type_keys("{ESC}", set_foreground=True)
    except Exception:
        pass
    _tap_escape()


def _cancel_group_delete_dialog() -> None:
    """Dismiss the synced-group dialog even when the buttons are invisible to UI Automation."""
    found = _dismiss_group_delete_dialog(_windows_for_dialog())
    for window in _chrome_window_list():
        _send_escape(window)
    if not found:
        log.info("sent Escape to Chrome before closing a tab")
    time.sleep(0.25)


def _runtime_key(window):
    try:
        runtime = tuple(window.element_info.runtime_id)
        if runtime:
            return runtime
    except Exception:
        pass
    try:
        return ("hwnd", int(window.handle))
    except Exception:
        return ("obj", id(window))


def _desktop_windows() -> list:
    Desktop = _import_desktop()
    try:
        return list(Desktop(backend="uia").windows())
    except Exception:
        return []


def _consider_menu_element(element, labels: list[str], candidates: list) -> None:
    name = " ".join(_window_title(element).split())
    if not name:
        return
    if name not in labels and len(labels) < 40:
        labels.append(name)
    if _is_remove_from_group_name(name):
        candidates.append(element)


def _click_remove_from_group(menu_windows, chrome_windows) -> bool:
    candidates = []
    labels = []
    for window in menu_windows:
        try:
            elements = list(window.descendants())[:120]
        except Exception:
            elements = []
        for element in elements:
            _consider_menu_element(element, labels, candidates)
    for window in chrome_windows:
        for control_type in ("MenuItem", "ListItem"):
            try:
                elements = window.descendants(control_type=control_type)
            except Exception:
                continue
            for element in elements:
                _consider_menu_element(element, labels, candidates)
    if not candidates:
        log.warning("Chrome tab menu items: %s", ", ".join(labels[:30]))
        return False
    candidates.sort(key=lambda item: len(_window_title(item)))
    try:
        candidates[0].click_input()
    except Exception:
        return False
    return True


def _open_tab_menu(tab) -> bool:
    try:
        tab.right_click_input()
        return True
    except Exception:
        pass
    try:
        tab.click_input()
        tab.type_keys("+{F10}")
        return True
    except Exception:
        return False


def _drag_tab_out_of_group(window, tab) -> None:
    """Move the tab along the strip so Chrome drops it outside the group."""
    rect = tab.rectangle()
    left, top, right, bottom = rect.left, rect.top, rect.right, rect.bottom
    if right - left < 10 or bottom - top < 10:
        return
    start_x = (left + right) // 2
    y = (top + bottom) // 2
    try:
        bounds = window.rectangle()
        end_x = min(start_x + 240, bounds.right - 40)
        if end_x - start_x < 80:
            end_x = max(bounds.left + 40, start_x - 240)
    except Exception:
        end_x = start_x + 240
    from pywinauto import mouse

    mouse.press(button="left", coords=(start_x, y))
    mouse.move(coords=(end_x, y))
    mouse.release(button="left", coords=(end_x, y))


def _chrome_window_list() -> list:
    Desktop = _import_desktop()
    return _chrome_windows(Desktop(backend="uia"))


def _windows_for_dialog() -> list:
    """Chrome windows, plus a top-level window whose title is the delete-group prompt."""
    chrome = _chrome_window_list()
    Desktop = _import_desktop()
    try:
        others = Desktop(backend="uia").windows()
    except Exception:
        return chrome
    extra = [window for window in others if _is_group_delete_prompt(_window_title(window))]
    return [*chrome, *extra]


def _find_tab(windows, title: str):
    found = (None, None)
    for window in windows:
        for tab in _tab_items(window):
            if _clean_chrome_title(_window_title(tab)) == title:
                found = (window, tab)
    return found


def _release_tab_from_group(title: str) -> bool:
    _cancel_group_delete_dialog()
    windows = _chrome_window_list()
    window, tab = _find_tab(windows, title)
    if tab is None:
        return False
    before = _desktop_windows()
    if not _open_tab_menu(tab):
        log.warning("could not open the Chrome tab menu for %s", title)
        return False
    time.sleep(0.45)
    before_keys = {_runtime_key(item) for item in before}
    fresh = [item for item in _desktop_windows() if _runtime_key(item) not in before_keys]
    if not _click_remove_from_group(fresh, windows):
        log.warning("Chrome tab menu had no Remove from group item for %s", title)
        _send_escape(window)
        return False
    log.info("removed Chrome tab from its group: %s", title)
    time.sleep(0.3)
    return True


def _close_one_tab(window, tab) -> bool:
    _restore_window(window)
    try:
        window.set_focus()
    except Exception:
        pass
    try:
        controls = tab.descendants()
    except Exception:
        controls = []
    for child in list(controls)[:40]:
        if not _is_tab_close_name(_window_title(child)):
            continue
        try:
            child.click_input()
            return True
        except Exception:
            break
    try:
        tab.click_input()
        window.set_focus()
        window.type_keys("^w", set_foreground=True)
        return True
    except Exception:
        return False


def _process_image(pid: int) -> str:
    """Full path of a process. Empty when the process cannot be opened."""
    import ctypes
    from ctypes import wintypes

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return ""
        return buf.value
    finally:
        kernel32.CloseHandle(handle)


def _first_claude_window(desktop):
    try:
        windows = desktop.windows()
    except Exception:
        return None
    for window in windows:
        try:
            pid = window.element_info.process_id
        except Exception:
            continue
        if _is_claude_exe(_process_image(pid)):
            return window
    return None


def _store_app_ids() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-StartApps | ForEach-Object { $_.AppID }",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line.strip() for line in completed.stdout.splitlines() if line.strip()]


_DEFER_CONTROL_TYPES = {"Document", "List", "DataGrid", "Table"}


def _name_is_new_chat(name: str) -> bool:
    cleaned = " ".join(name.replace("+", " ").split()).casefold()
    return cleaned in {"new chat", "new task"}


def _name_is_show_sidebar(name: str) -> bool:
    cleaned = " ".join(name.split()).casefold()
    return cleaned in {"show sidebar", "seitenleiste anzeigen"}


def _control_type(element) -> str:
    try:
        return element.element_info.control_type or ""
    except Exception:
        return ""


def _walk_controls(window, limit: int = 5000):
    """Visit controls, leaving the message transcript until the toolbar is done.

    Text nodes are skipped so a long chat cannot use up the search budget.
    """
    queue = [window]
    deferred = []
    seen = 0
    while (queue or deferred) and seen < limit:
        if not queue:
            queue.append(deferred.pop(0))
        current = queue.pop(0)
        try:
            children = current.children()
        except Exception:
            continue
        for child in children:
            if _control_type(child) == "Text":
                continue
            seen += 1
            yield child
            if _control_type(child) in _DEFER_CONTROL_TYPES:
                deferred.append(child)
            else:
                queue.append(child)
            if seen >= limit:
                break


def _find_named(window, predicate, limit: int = 5000):
    for child in _walk_controls(window, limit):
        if predicate(_window_title(child)):
            return child
    return None


def _find_new_chat(window, limit: int = 5000):
    return _find_named(window, _name_is_new_chat, limit)


def _interactive_names(window, limit: int = 30) -> list[str]:
    names = []
    for child in _walk_controls(window):
        if _control_type(child) not in {"Button", "Hyperlink"}:
            continue
        name = " ".join(_window_title(child).split())
        if not name:
            continue
        names.append(name)
        if len(names) >= limit:
            break
    return names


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
        self._chrome_tabs = ChromeTabSession()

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
        self._close_previous_chat_tabs(chat)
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

    def _close_previous_chat_tabs(self, chat: str) -> None:
        def list_tabs() -> list[str] | None:
            try:
                return self._read_chrome_tab_titles()
            except Exception:
                log.warning("could not list Chrome tabs", exc_info=True)
                return None

        def close_tabs(titles: list[str]) -> None:
            log.info("closing Chrome tabs from the previous chat: %s", ", ".join(titles))
            try:
                closed = self._close_listed_chrome_tabs(titles)
            except Exception:
                log.warning("could not close Chrome tabs from the previous chat", exc_info=True)
                return
            log.info("closed %s of %s Chrome tabs from the previous chat", closed, len(titles))

        apply_chrome_cleanup(self._chrome_tabs, chat, list_tabs, close_tabs)

    def _read_chrome_tab_titles(self) -> list[str] | None:
        Desktop = _import_desktop()
        windows = _chrome_windows(Desktop(backend="uia"))
        if not windows:
            return []
        titles: list[str] = []
        for window in windows:
            tabs = _tab_items(window)
            if not tabs:
                if _clean_chrome_title(_window_title(window)):
                    log.warning("Chrome is open but its tabs were not visible")
                    return None
                continue
            for tab in tabs:
                title = _clean_chrome_title(_window_title(tab))
                if title and title.casefold() not in {"google chrome", "chrome"}:
                    titles.append(title)
        return titles

    def _close_listed_chrome_tabs(self, titles: list[str]) -> int:
        """Close one tab, then read the strip again. A stale list misses the next tab."""
        from collections import Counter

        pending = Counter(titles)
        closed = 0
        attempts = sum(pending.values()) * 2
        for _ in range(max(attempts, 1)):
            if sum(pending.values()) <= 0:
                break
            if not self._close_one_pending_tab(pending):
                break
            closed += 1
            time.sleep(0.3)
        return closed

    def _close_one_pending_tab(self, pending) -> bool:
        _cancel_group_delete_dialog()
        for window in _chrome_window_list():
            _restore_window(window)
            tabs = _tab_items(window)
            titles_now = [_clean_chrome_title(_window_title(tab)) for tab in tabs]
            target = next_close_title(titles_now, list(pending.elements()))
            if target is None:
                continue
            for tab, title in reversed(list(zip(tabs, titles_now))):
                if title != target:
                    continue
                before = titles_now.count(title)
                _release_tab_from_group(title)
                window, tab = _find_tab(_chrome_window_list(), title)
                if tab is None:
                    pending[title] -= 1
                    return True
                if not _close_one_tab(window, tab):
                    _cancel_group_delete_dialog()
                    return False
                time.sleep(0.25)
                if _open_tab_count(window, title) < before:
                    pending[title] -= 1
                    return True
                _cancel_group_delete_dialog()
                window, tab = _find_tab(_chrome_window_list(), title)
                if tab is not None:
                    try:
                        _drag_tab_out_of_group(window, tab)
                        log.info("dragged Chrome tab out of its group: %s", title)
                    except Exception:
                        log.warning(
                            "could not drag the Chrome tab out of its group",
                            exc_info=True,
                        )
                    time.sleep(0.3)
                    window, tab = _find_tab(_chrome_window_list(), title)
                    if tab is None:
                        pending[title] -= 1
                        return True
                    if _close_one_tab(window, tab):
                        time.sleep(0.25)
                        if _open_tab_count(window, title) < before:
                            pending[title] -= 1
                            return True
                _cancel_group_delete_dialog()
                return False
        return False

    def _require_windows(self) -> None:
        if sys.platform != "win32":
            raise DriverError("windows driver only runs on Windows")

    def _window(self, timeout: float = 5):
        Desktop = _import_desktop()
        desktop = Desktop(backend="uia")
        deadline = time.monotonic() + timeout
        while True:
            try:
                titled = desktop.window(title_re=WINDOW_TITLE_RE)
                if titled.exists(timeout=0):
                    return titled
            except Exception:
                pass
            found = _first_claude_window(desktop)
            if found is not None:
                return found
            if time.monotonic() >= deadline:
                raise DriverError("Claude Desktop window not found")
            time.sleep(0.2)

    def _window_exists(self) -> bool:
        try:
            self._window(timeout=1)
        except DriverError:
            return False
        return True

    def _composer_ready(self) -> bool:
        try:
            self._window(timeout=1)
        except DriverError:
            return False
        return True

    def _launch_claude(self) -> None:
        local = os.environ.get("LOCALAPPDATA", "")
        root = Path(local) / "AnthropicClaude" if local else Path("AnthropicClaude")
        try:
            exe = resolve_claude_exe(self.claude_path, root)
        except DriverError:
            if self.claude_path.strip():
                raise
            self._start_store_app()
            return
        self._start_process(exe)

    def _start_store_app(self) -> None:
        aumid = choose_store_aumid(_store_app_ids())
        if not aumid:
            raise DriverError(NOT_FOUND)
        explorer = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe")
        try:
            subprocess.Popen(store_launch_args(aumid, explorer), close_fds=True)
        except OSError as exc:
            raise DriverError(f"could not start Claude Desktop: {exc}") from exc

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
            sidebar = _find_named(window, _name_is_show_sidebar)
            if sidebar is not None:
                sidebar.click_input()
                time.sleep(0.4)
                target = _find_new_chat(self._window())
        if target is None:
            log.warning(
                "new chat control was not found; saw %s",
                ", ".join(_interactive_names(window)),
            )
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
