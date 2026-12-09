"""Driver interface. The API calls run(); each backend implements the two steps."""

from __future__ import annotations


class DriverError(Exception):
    """The desktop driver could not submit a prompt or read a reply."""


class Driver:
    def ensure_ready(self) -> None:
        """Make sure the composer can take a prompt. The fake driver does nothing."""
        return

    def submit(self, prompt: str, *, chat: str = "new") -> None:
        raise NotImplementedError

    def wait_for_reply(self, timeout: float) -> str:
        raise NotImplementedError

    def run(self, prompt: str, timeout: float, *, chat: str = "new") -> str:
        self.ensure_ready()
        self.submit(prompt, chat=chat)
        return self.wait_for_reply(timeout)
