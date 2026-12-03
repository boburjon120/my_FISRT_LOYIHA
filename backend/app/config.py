"""Application settings loaded from environment variables (see .env.example)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram
    bot_token: SecretStr = Field(default=SecretStr(""), description="Token from @BotFather")
    bot_username: str = "Qorbobo2027Bot"
    webapp_url: str = ""  # public HTTPS URL of the Mini App (empty = no Mini App buttons)
    admin_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)

    # Database
    database_url: str = "postgresql+asyncpg://qorbobo:qorbobo@localhost:5432/qorbobo"
    database_echo: bool = False
    redis_url: str = ""  # optional; reserved for FSM storage / rate limiting at scale

    # API
    api_cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    init_data_ttl_seconds: int = 24 * 60 * 60
    public_api_url: str = ""  # used to build absolute image URLs (optional)

    # Behaviour
    default_language: str = "uz"
    rate_limit_per_minute: int = 60  # API write requests per user per minute
    bot_rate_limit_per_10s: int = 30  # bot messages + button presses per user per 10 s
    fonts_dir: str = ""  # optional custom font directory

    @field_validator("admin_ids", "api_cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value):  # type: ignore[no-untyped-def]
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []
            if value.startswith("["):
                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, int):
            return [value]
        return value

    @field_validator("database_url", mode="after")
    @classmethod
    def _async_driver(cls, value: str) -> str:
        """Hosting providers (Railway, Render, Heroku) hand out plain postgres:// URLs; use asyncpg."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix):]
        return value

    @property
    def bot_link(self) -> str:
        return f"https://t.me/{self.bot_username}"

    def start_link(self, payload: str) -> str:
        return f"{self.bot_link}?start={payload}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
