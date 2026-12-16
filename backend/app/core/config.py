from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_asyncpg_url(url: str) -> str:
    """Normalize a Postgres URL (e.g. Neon) for SQLAlchemy + asyncpg."""
    parts = urlsplit(url)
    scheme = "postgresql+asyncpg" if parts.scheme in {"postgres", "postgresql"} else parts.scheme

    params: list[tuple[str, str]] = []
    seen_ssl = False
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key == "channel_binding":
            continue
        if key == "sslmode" and value == "require":
            if not seen_ssl:
                params.append(("ssl", "require"))
                seen_ssl = True
            continue
        if key == "ssl":
            seen_ssl = True
        params.append((key, value))

    return urlunsplit((scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Payoice API"
    environment: Literal["local", "staging", "production"] = "local"
    log_level: str = "INFO"

    database_url: str
    jwt_secret: SecretStr
    anthropic_api_key: SecretStr | None = None

    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:4200"]
    public_base_url: str = "http://localhost:8000"
    business_timezone: str = "Asia/Kolkata"

    @field_validator("business_timezone")
    @classmethod
    def validate_business_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        return normalize_asyncpg_url(value)

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_min_length(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("jwt_secret must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
