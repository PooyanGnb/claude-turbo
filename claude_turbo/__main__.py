"""Listen until the process stops. The listen port is the port the router forwards."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import uvicorn

from claude_turbo.app import create_app
from claude_turbo.config import load_config
from claude_turbo.drivers import DriverError, build_driver
from claude_turbo.store import Store


def configure_logging(log_file: str) -> None:
    """Send claude-turbo logs to a file. Console status stays a separate print."""
    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"could not open log file {path}: {exc}") from exc
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("claude_turbo")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for existing in list(logger.handlers):
        logger.removeHandler(existing)
        existing.close()
    logger.addHandler(handler)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="claude-turbo")
    parser.add_argument("--config", default="config.toml", help="path to config.toml")
    args = parser.parse_args(argv)
    settings = load_config(Path(args.config))
    configure_logging(settings.log_file)
    store = Store(settings.database)
    try:
        driver = build_driver(
            settings.driver,
            claude_path=settings.claude_path,
            claude_model=settings.claude_model,
        )
    except DriverError as exc:
        raise SystemExit(str(exc)) from exc
    app = create_app(settings, store, driver)
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
