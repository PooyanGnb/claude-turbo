"""Decide which Chrome tabs belong to the previous Claude chat.

A tab is identified by its title. Tabs already open when a chat starts are
kept. When the next request asks for a new chat, the current Claude chat is
asked to close the tabs that appeared after that. `continue` leaves them
open. Chrome itself is not quit.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable


class ChromeTabSession:
    def __init__(self) -> None:
        self._baseline: Counter[str] | None = None

    @property
    def has_baseline(self) -> bool:
        return self._baseline is not None

    def tabs_to_close(self, chat: str, open_titles: list[str]) -> list[str]:
        """Return titles to close, newest first. Updates the kept-tab baseline."""
        current = Counter(open_titles)
        if self._baseline is None:
            self._baseline = current
            return []
        if chat != "new":
            return []
        extras: list[str] = []
        seen: Counter[str] = Counter()
        for title in reversed(open_titles):
            seen[title] += 1
            if seen[title] > self._baseline.get(title, 0):
                extras.append(title)
        self._baseline = Counter(
            {
                title: min(count, current[title])
                for title, count in self._baseline.items()
                if current[title] > 0
            }
        )
        return extras


def close_tabs_prompt(titles: list[str]) -> str:
    """Ask the current Claude chat to close the tabs it opened."""
    listed = ", ".join(titles)
    return (
        "Close the Chrome tabs this chat opened: "
        f"{listed}. "
        "Leave every other tab open. "
        "Do not click Gruppe löschen or Delete group. "
        "If that dialog appears, click Abbrechen or Cancel, remove the tab from the group, "
        "then close the tab. "
        "When you are done, reply with exactly the word closed."
    )


def next_close_title(open_titles: list[str], pending: list[str]) -> str | None:
    """The newest open tab that is still on the close list."""
    owed = Counter(pending)
    for title in reversed(open_titles):
        if owed[title] > 0:
            return title
    return None


def apply_chrome_cleanup(
    session: ChromeTabSession,
    chat: str,
    list_tabs: Callable[[], list[str] | None],
    close_tabs: Callable[[list[str]], None],
) -> list[str]:
    """Close tabs from the previous chat. A failed listing leaves the baseline alone."""
    if chat != "new" and session.has_baseline:
        return []
    try:
        open_titles = list_tabs()
    except Exception:
        return []
    if open_titles is None:
        return []
    extras = session.tabs_to_close(chat, open_titles)
    if not extras:
        return []
    try:
        close_tabs(extras)
    except Exception:
        return extras
    return extras
