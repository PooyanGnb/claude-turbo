from claude_turbo.drivers.chrome_tabs import (
    ChromeTabSession,
    apply_chrome_cleanup,
    close_tabs_prompt,
    next_close_title,
)
from collections import Counter

from claude_turbo.drivers.windows import (
    WindowsDriver,
    _abbrechen_point,
    _cancel_near,
    _clean_chrome_title,
    _give_up_on_tab,
    _is_chrome_exe,
    _is_dialog_cancel_name,
    _is_group_delete_button,
    _is_group_delete_prompt,
    _is_remove_from_group_name,
    _is_tab_close_name,
    _tab_close_point,
)


def test_chrome_exe_name() -> None:
    assert _is_chrome_exe(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    assert not _is_chrome_exe(r"C:\Windows\System32\notepad.exe")


def test_tab_close_name_accepts_english_and_german() -> None:
    assert _is_tab_close_name("Close")
    assert _is_tab_close_name("Schließen")
    assert _is_tab_close_name("Close Wikipedia")
    assert not _is_tab_close_name("Wikipedia")
    assert not _is_tab_close_name("Beispieldomäne")


class _DialogNode:
    def __init__(self, name: str, children: list | None = None) -> None:
        self._name = name
        self._children = children or []
        self._parent = None
        for child in self._children:
            child._parent = self

    def window_text(self) -> str:
        return self._name

    def children(self) -> list:
        return list(self._children)

    def parent(self):
        return self._parent


def test_synced_group_prompt_is_not_treated_as_a_normal_close() -> None:
    assert _is_group_delete_prompt("Tab schließen und Gruppe löschen?")
    assert _is_group_delete_prompt("Close tab and delete group?")
    assert not _is_group_delete_prompt("Wikipedia")
    assert _is_group_delete_button("Gruppe löschen")
    assert not _is_group_delete_button("Tab schließen und Gruppe löschen?")
    assert _is_dialog_cancel_name("Abbrechen")
    assert not _is_dialog_cancel_name("Gruppe löschen")
    assert _is_remove_from_group_name("Aus Gruppe entfernen")
    assert _is_remove_from_group_name("Tab aus Gruppe entfernen")
    assert _is_remove_from_group_name("Remove from group")
    assert not _is_remove_from_group_name("Gruppe löschen")
    assert not _is_remove_from_group_name("Tab schließen und Gruppe löschen?")


def test_group_dialog_cancel_is_abbrechen_not_delete() -> None:
    delete = _DialogNode("Gruppe löschen")
    cancel = _DialogNode("Abbrechen")
    row = _DialogNode("", [delete, cancel])
    title = _DialogNode("Tab schließen und Gruppe löschen?")
    _DialogNode("", [title, _DialogNode("Nicht mehr fragen"), row])
    assert _cancel_near(title) is cancel
    assert _cancel_near(delete) is cancel


def test_chrome_title_suffix_is_removed() -> None:
    assert _clean_chrome_title("Roster - Google Chrome") == "Roster"
    assert _clean_chrome_title("Roster - Chrome") == "Roster"


def test_abbrechen_is_to_the_right_of_gruppe_loeschen() -> None:
    x, y = _abbrechen_point(400, 300, 520, 332)
    assert x > 520
    assert y == 316
    close_x, close_y = _tab_close_point(100, 20, 240, 48)
    assert close_x < 240
    assert close_y == 34


def test_a_tab_that_will_not_close_is_skipped_after_two_tries() -> None:
    pending = Counter({"Hacker News": 1, "Wikipedia": 1})
    fails: Counter[str] = Counter()
    assert _give_up_on_tab(pending, fails, "Hacker News") is False
    assert pending["Hacker News"] == 1
    assert _give_up_on_tab(pending, fails, "Hacker News") is True
    assert pending["Hacker News"] == 0
    assert pending["Wikipedia"] == 1


def test_next_close_picks_the_newest_remaining_tab() -> None:
    open_tabs = ["Beispieldomäne", "Wikipedia", "Hacker News"]
    assert next_close_title(open_tabs, ["Wikipedia", "Hacker News"]) == "Hacker News"
    assert next_close_title(["Beispieldomäne", "Wikipedia"], ["Wikipedia"]) == "Wikipedia"
    assert next_close_title(["Beispieldomäne"], ["Wikipedia", "Hacker News"]) is None


def test_first_job_remembers_open_tabs_and_closes_nothing() -> None:
    session = ChromeTabSession()
    assert session.tabs_to_close("new", ["Mail", "Calendar"]) == []
    assert session.tabs_to_close("continue", ["Mail", "Calendar", "Roster"]) == []


def test_new_chat_closes_only_tabs_opened_by_the_previous_chat() -> None:
    session = ChromeTabSession()
    session.tabs_to_close("continue", ["Mail"])
    assert session.tabs_to_close("new", ["Mail", "Roster", "Roster"]) == ["Roster", "Roster"]
    assert session.tabs_to_close("new", ["Mail", "Other"]) == ["Other"]


def test_kept_tab_stays_when_a_newer_tab_has_the_same_title() -> None:
    session = ChromeTabSession()
    session.tabs_to_close("new", ["New Tab"])
    assert session.tabs_to_close("new", ["New Tab", "New Tab"]) == ["New Tab"]


def test_failed_listing_does_not_forget_the_baseline() -> None:
    session = ChromeTabSession()
    apply_chrome_cleanup(session, "new", lambda: ["Mail"], lambda titles: None)
    closed: list[str] = []
    apply_chrome_cleanup(session, "new", lambda: None, lambda titles: closed.extend(titles))
    assert closed == []
    apply_chrome_cleanup(
        session,
        "new",
        lambda: ["Mail", "Roster"],
        lambda titles: closed.extend(titles),
    )
    assert closed == ["Roster"]


def test_close_tabs_prompt_names_the_tabs_and_refuses_group_delete() -> None:
    prompt = close_tabs_prompt(["Wikipedia", "Hacker News"])
    assert "Wikipedia" in prompt
    assert "Hacker News" in prompt
    assert "Gruppe löschen" in prompt
    assert "exactly the word closed" in prompt


def test_driver_asks_the_current_chat_before_a_new_chat() -> None:
    driver = WindowsDriver()
    state = {"titles": ["Mail"]}
    asked: list[str] = []
    driver._read_chrome_tab_titles = lambda: list(state["titles"])
    driver._ask_current_chat = lambda prompt: asked.append(prompt)

    driver._close_previous_chat_tabs("new")
    state["titles"] = ["Mail", "Roster"]
    driver._close_previous_chat_tabs("continue")
    assert asked == []

    driver._close_previous_chat_tabs("new")
    assert asked == [close_tabs_prompt(["Roster"])]
