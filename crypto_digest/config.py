"""Application configuration loaded from the process environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass


class ConfigurationError(ValueError):
    """Raised when required application settings are missing or blank."""


@dataclass(frozen=True)
class Settings:
    api_key: str
    app_email: str
    app_pass: str
    personal_email: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        names = {
            "API_KEY": "api_key",
            "APP_EMAIL": "app_email",
            "APP_PASS": "app_pass",
            "PERSONAL_EMAIL": "personal_email",
        }
        missing = [name for name in names if not env.get(name, "").strip()]
        if missing:
            raise ConfigurationError(
                "Missing or empty required environment variable(s): "
                + ", ".join(missing)
            )
        return cls(**{attribute: env[name].strip() for name, attribute in names.items()})
