"""Append-only record of who called, what they sent, and how the job finished."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

from claude_turbo.store import utcnow

log = logging.getLogger("claude_turbo.request_log")


class RequestLog:
    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()

    def write(self, **fields: Any) -> None:
        if not self.path:
            return
        record = {"time": utcnow(), **fields}
        line = json.dumps(record, ensure_ascii=False) + "\n"
        try:
            path = Path(self.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock:
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(line)
        except OSError:
            log.warning("could not write the request log %s", self.path, exc_info=True)
