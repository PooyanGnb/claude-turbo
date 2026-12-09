"""POST a finished job to its return URL."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx

# Five attempts. The first is immediate. These are the waits before the rest.
RETRY_WAITS = (2, 5, 15, 30)
RETRY_STATUS = {408, 429}


def deliver(
    url: str,
    payload: dict[str, Any],
    token: str,
    client: httpx.Client,
    *,
    waits: tuple[float, ...] = RETRY_WAITS,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    headers = {}
    if token:
        headers["X-Claude-Turbo-Token"] = token
    last_error: str | None = None
    schedule = (0.0, *waits)
    for attempt, pause in enumerate(schedule, start=1):
        if pause:
            sleep(pause)
        try:
            response = client.post(url, json=payload, headers=headers, follow_redirects=False)
        except httpx.HTTPError as exc:
            last_error = str(exc)
            continue
        if response.status_code in RETRY_STATUS or response.status_code >= 500:
            last_error = f"HTTP {response.status_code}"
            continue
        if 200 <= response.status_code < 300:
            return attempt, None
        return attempt, f"HTTP {response.status_code}"
    return len(schedule), last_error
