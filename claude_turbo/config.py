"""Load config.toml.

Defaults match the assumptions in docs/questions.md. Change the file on the
laptop when an answer there replaces an assumption. This module does not
read the questions file.
"""

from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    api_token: str
    webhook_token: str
    allowlist: tuple[str, ...]
    job_timeout_seconds: float
    driver: str
    database: str
    log_prompts: bool
    claude_path: str
    log_file: str = "claude-turbo.log"
    request_log: str = "claude-turbo-requests.log"
    claude_model: str = "Sonnet 5.5"


class ReturnUrlError(ValueError):
    """The return URL is missing a scheme or is not on the allowlist."""


def load_config(path: Path) -> Settings:
    if not path.is_file():
        raise SystemExit(
            f"config not found: {path}. Copy config.example.toml to config.toml and set api_token."
        )
    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"could not read {path}: {exc}") from exc

    token = str(raw.get("api_token", "")).strip()
    if token in {"", "change-me"}:
        raise SystemExit(
            "Set api_token in config.toml. The example value change-me is not accepted."
        )

    try:
        port = int(raw.get("port", 8787))
    except (TypeError, ValueError) as exc:
        raise SystemExit("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise SystemExit("port must be between 1 and 65535")

    try:
        timeout = float(raw.get("job_timeout_seconds", 720))
    except (TypeError, ValueError) as exc:
        raise SystemExit("job_timeout_seconds must be a number") from exc
    if timeout <= 0:
        raise SystemExit("job_timeout_seconds must be greater than 0")

    allowlist = raw.get("allowlist", [])
    if not isinstance(allowlist, list) or not all(isinstance(item, str) for item in allowlist):
        raise SystemExit("allowlist must be a list of strings")

    driver = str(raw.get("driver", "auto"))
    if driver not in {"auto", "fake", "windows"}:
        raise SystemExit("driver must be auto, fake, or windows")
    if driver == "auto":
        driver = "windows" if sys.platform == "win32" else "fake"

    log_prompts = raw.get("log_prompts", False)
    if not isinstance(log_prompts, bool):
        raise SystemExit("log_prompts must be true or false")

    log_file = raw.get("log_file", "claude-turbo.log")
    if not isinstance(log_file, str):
        raise SystemExit("log_file must be a string")
    log_file = log_file.strip() or "claude-turbo.log"

    request_log = raw.get("request_log", "claude-turbo-requests.log")
    if not isinstance(request_log, str):
        raise SystemExit("request_log must be a string")
    request_log = request_log.strip()

    return Settings(
        host=str(raw.get("host", "0.0.0.0")),
        port=port,
        api_token=token,
        webhook_token=str(raw.get("webhook_token", "")).strip(),
        allowlist=tuple(allowlist),
        job_timeout_seconds=timeout,
        driver=driver,
        database=str(raw.get("database", "claude-turbo.db")),
        log_prompts=log_prompts,
        claude_path=str(raw.get("claude_path", "")).strip(),
        log_file=log_file,
        request_log=request_log,
        claude_model=str(raw.get("claude_model", "Sonnet 5.5")).strip(),
    )


def check_return_url(url: str, allowlist: tuple[str, ...] | list[str]) -> None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ReturnUrlError("return_url must be an http or https URL")
    if not allowlist:
        return
    host = parsed.hostname.lower()
    for entry in allowlist:
        item = entry.strip()
        if not item:
            continue
        if "://" in item:
            allowed = urlparse(item)
            if parsed.scheme == allowed.scheme and host == (allowed.hostname or "").lower():
                return
        elif host == item.lower():
            return
    raise ReturnUrlError("return_url host is not on the allowlist")
