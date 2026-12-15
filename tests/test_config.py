import sys
from pathlib import Path

import pytest

from claude_turbo.config import ReturnUrlError, check_return_url, load_config


def _write(path: Path, **overrides: object) -> Path:
    values = {
        "host": "127.0.0.1",
        "port": 8787,
        "api_token": "real-token",
        "webhook_token": "",
        "allowlist": [],
        "job_timeout_seconds": 600,
        "driver": "auto",
        "database": "claude-turbo.db",
        "log_prompts": False,
        "claude_path": "",
    }
    values.update(overrides)
    lines = []
    for key, value in values.items():
        if isinstance(value, bool):
            lines.append(f"{key} = {'true' if value else 'false'}")
        elif isinstance(value, list):
            inner = ", ".join(repr(item) for item in value)
            lines.append(f"{key} = [{inner}]")
        elif isinstance(value, str):
            lines.append(f'{key} = "{value}"')
        else:
            lines.append(f"{key} = {value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_example_token_is_rejected() -> None:
    with pytest.raises(SystemExit, match="change-me"):
        load_config(Path("config.example.toml"))


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="config not found"):
        load_config(tmp_path / "missing.toml")


def test_omitted_timeout_is_twelve_minutes(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('api_token = "real-token"\n', encoding="utf-8")
    settings = load_config(path)
    assert settings.job_timeout_seconds == 720
    assert settings.log_file == "claude-turbo.log"
    assert settings.request_log == "claude-turbo-requests.log"
    assert settings.claude_model == "Sonnet 5.5"


def test_blank_log_file_uses_the_default(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('api_token = "real-token"\nlog_file = "  "\n', encoding="utf-8")
    assert load_config(path).log_file == "claude-turbo.log"


def test_auto_driver_matches_platform(tmp_path: Path) -> None:
    settings = load_config(_write(tmp_path / "config.toml"))
    expected = "windows" if sys.platform == "win32" else "fake"
    assert settings.driver == expected
    assert settings.port == 8787
    assert settings.allowlist == ()


def test_return_url_rules() -> None:
    check_return_url("https://onboard.example/hook", [])
    check_return_url("https://onboard.example/hook", ["onboard.example"])
    check_return_url("https://onboard.example/hook", ["https://onboard.example"])
    with pytest.raises(ReturnUrlError, match="allowlist"):
        check_return_url("https://other.example/hook", ["onboard.example"])
    with pytest.raises(ReturnUrlError, match="http or https"):
        check_return_url("ftp://onboard.example/hook", [])
