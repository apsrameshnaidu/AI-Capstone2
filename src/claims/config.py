"""Load model settings (model name and Groq API key) from the project's .env file."""

from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


class ConfigError(Exception):
    """Raised when a required setting is missing from .env."""


@dataclass(frozen=True)
class Settings:
    """Model connection settings. The API key is never included in repr."""

    model: str
    api_key: str

    def __repr__(self) -> str:
        return f"Settings(model={self.model!r}, api_key='***')"


def load_settings(env_path: Path = Path(".env")) -> Settings:
    """Read `model` and the Groq API key (`groq-api-key`, or `api-key`) from the .env file."""
    values = {key: (value or "").strip() for key, value in dotenv_values(env_path).items()}
    model = values.get("model", "")
    api_key = values.get("groq-api-key") or values.get("api-key", "")
    if not model:
        raise ConfigError("missing 'model' in .env")
    if not api_key:
        raise ConfigError("missing 'groq-api-key' in .env")
    return Settings(model=model, api_key=api_key)
