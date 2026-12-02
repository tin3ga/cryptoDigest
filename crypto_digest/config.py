"""Application configuration loaded from the process environment."""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_TIMEOUT = 30.0


class ConfigurationError(ValueError):
    """Raised when required application settings are missing or blank."""


@dataclass(frozen=True)
class Settings:
    api_key: str
    app_email: str
    app_pass: str
    personal_email: str
    smtp_host: str = SMTP_HOST
    smtp_port: int = SMTP_PORT
    smtp_timeout: float = SMTP_TIMEOUT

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
        values = {attribute: env[name].strip() for name, attribute in names.items()}
        try:
            smtp_port = int(env.get("SMTP_PORT", str(SMTP_PORT)))
            smtp_timeout = float(env.get("SMTP_TIMEOUT", str(SMTP_TIMEOUT)))
        except ValueError as exc:
            raise ConfigurationError(
                "SMTP_PORT must be an integer and SMTP_TIMEOUT must be a number"
            ) from exc
        smtp_host = env.get("SMTP_HOST", SMTP_HOST).strip()
        if not smtp_host:
            raise ConfigurationError("SMTP_HOST must not be empty")
        if not 1 <= smtp_port <= 65535:
            raise ConfigurationError("SMTP_PORT must be between 1 and 65535")
        if not math.isfinite(smtp_timeout) or smtp_timeout <= 0:
            raise ConfigurationError("SMTP_TIMEOUT must be a finite positive number")
        return cls(
            **values,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_timeout=smtp_timeout,
        )
