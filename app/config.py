from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="LEDGERLENS_", extra="ignore")

    database_url: str = "postgresql+asyncpg://ledgerlens:ledgerlens@localhost:5432/ledgerlens"
    max_upload_bytes: int = 5_000_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
