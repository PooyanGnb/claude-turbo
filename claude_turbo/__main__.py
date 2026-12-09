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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="claude-turbo")
    parser.add_argument("--config", default="config.toml", help="path to config.toml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_config(Path(args.config))
    store = Store(settings.database)
    try:
        driver = build_driver(settings.driver, claude_path=settings.claude_path)
    except DriverError as exc:
        raise SystemExit(str(exc)) from exc
    app = create_app(settings, store, driver)
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
