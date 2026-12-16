from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_min_length(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("jwt_secret must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()