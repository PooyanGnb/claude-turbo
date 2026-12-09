"""Stand-in driver for machines that are not the office laptop."""

from __future__ import annotations

from claude_turbo.drivers.base import Driver, DriverError


class FakeDriver(Driver):
    """Returns the prompt with a fixed prefix. Does not touch Claude Desktop."""

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.chats: list[str] = []
        self._pending: str | None = None

    def submit(self, prompt: str, *, chat: str = "new") -> None:
        self.prompts.append(prompt)
        self.chats.append(chat)
        self._pending = prompt

    def wait_for_reply(self, timeout: float) -> str:
        del timeout
        if self._pending is None:
            raise DriverError("no prompt was submitted")
        reply = f"fake-driver: {self._pending}"
        self._pending = None
        return reply
