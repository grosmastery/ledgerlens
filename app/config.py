from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="LEDGERLENS_", extra="ignore")

    database_url: str = "postgresql+asyncpg://ledgerlens:ledgerlens@localhost:5432/ledgerlens"
    max_upload_bytes: int = 5_000_000

    llm_api_key: str | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = Field(default=10.0, gt=0)
    llm_min_confidence: float = Field(default=0.7, ge=0, le=1)
    llm_concurrency: int = Field(default=4, ge=1, le=32)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
