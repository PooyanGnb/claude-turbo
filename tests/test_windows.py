import sys

import pytest

from claude_turbo.drivers import build_driver
from claude_turbo.drivers.base import DriverError
from claude_turbo.drivers.windows import WindowsDriver, next_stable_count


def test_stable_count_waits_for_unchanged_text() -> None:
    assert next_stable_count("old", "old", "old", 0) == 0
    assert next_stable_count("old", "old", "old\nreply", 0) == 0
    assert next_stable_count("old", "old\nreply", "old\nreply", 0) == 1
    assert next_stable_count("old", "old\nreply", "old\nreply", 1) == 2
    assert next_stable_count("old", "old\nreply", "old\nreply more", 1) == 0


def test_windows_driver_refuses_other_platforms() -> None:
    if sys.platform == "win32":
        pytest.skip("this check is for development machines")
    with pytest.raises(DriverError, match="only runs on Windows"):
        build_driver("windows")
    with pytest.raises(DriverError, match="only runs on Windows"):
        WindowsDriver().submit("hello")
