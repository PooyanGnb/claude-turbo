"""Build the driver named in config. `auto` is resolved before this is called."""

from __future__ import annotations

import sys

from claude_turbo.drivers.base import Driver, DriverError
from claude_turbo.drivers.fake import FakeDriver
from claude_turbo.drivers.windows import WindowsDriver

__all__ = ["Driver", "DriverError", "FakeDriver", "WindowsDriver", "build_driver"]


def build_driver(name: str, *, claude_path: str = "", claude_model: str = "Sonnet 5.5") -> Driver:
    if name == "fake":
        return FakeDriver()
    if name == "windows":
        if sys.platform != "win32":
            raise DriverError("driver 'windows' only runs on Windows")
        return WindowsDriver(claude_path=claude_path, claude_model=claude_model)
    raise DriverError(f"unknown driver {name!r}")
