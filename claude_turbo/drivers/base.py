"""Driver interface. The API calls run(); each backend implements the two steps."""

from __future__ import annotations


class DriverError(Exception):
    """The desktop driver could not submit a prompt or read a reply."""


class Driver:
    def submit(self, prompt: str) -> None:
        raise NotImplementedError

    def wait_for_reply(self, timeout: float) -> str:
        raise NotImplementedError

    def run(self, prompt: str, timeout: float) -> str:
        self.submit(prompt)
        return self.wait_for_reply(timeout)
