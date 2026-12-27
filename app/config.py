"""Environment-backed configuration for BillHawk."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "BillHawk"
    GROQ_API_KEY: str = ""
    GROQ_PRIMARY_MODEL: str = "groq/llama-3.3-70b-versatile"
    GROQ_FALLBACK_MODEL: str = "groq/llama-3.1-8b-instant"
    GROQ_VISION_MODEL: str = "qwen/qwen3.8-27b"
    MAX_UPLOAD_MB: int = 4

    # Optional Vercel environment variables for dynamic CORS origins
    VERCEL_URL: str = ""
    VERCEL_PROJECT_PRODUCTION_URL: str = ""

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def groq_configured(self) -> bool:
        key = self.GROQ_API_KEY.strip()
        return bool(key) and key != "your_groq_api_key_here"


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
