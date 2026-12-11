from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+asyncpg://lattice:lattice@localhost:5432/lattice"
    )
    base_url: str = Field(default="http://localhost:8000")
    cors_origins: str = Field(default="http://localhost:3000,http://localhost:5173")
    testing: bool = Field(default=False)
    enable_openapi: bool = Field(default=True)

    dev_auth_enabled: bool = Field(default=False)
    dev_auth_sub: str = Field(default="dev-user")
    dev_auth_name: str = Field(default="")

    lease_ttl_seconds: int = Field(default=60)
    max_fork_width: int = Field(default=10)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
