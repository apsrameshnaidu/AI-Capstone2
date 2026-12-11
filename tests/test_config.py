"""Tests for loading settings from .env."""

from pathlib import Path

import pytest

from claims.config import ConfigError, Settings, load_settings


def test_loads_model_and_key(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("model=test-model\napi-key=secret-value\n", encoding="utf-8")
    settings = load_settings(env)
    assert settings.model == "test-model"
    assert settings.api_key == "secret-value"
    assert "secret-value" not in repr(settings)


def test_extra_base_url_is_ignored(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("model=m\napi-key=k\nbase-url=https://example.test/v1\n", encoding="utf-8")
    settings = load_settings(env)
    assert settings == Settings("m", "k")


def test_missing_api_key_names_key_only(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("model=private-model-name\n", encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_settings(env)
    message = str(exc_info.value)
    assert "groq-api-key" in message
    assert "private-model-name" not in message


def test_reads_groq_api_key(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("model=m\ngroq-api-key=gk\napi-key=old\n", encoding="utf-8")
    assert load_settings(env) == Settings("m", "gk")
