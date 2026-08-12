from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "AlphaLens NEPSE Data Engine"
    API_V1_STR: str = "/api/v1"

    # Database & Redis
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nepse_db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # External Scraper Endpoints
    ALL_SCRAPER_BASE_URL: str = "https://samirwagle.github.io/Nepse-All-Scraper/api"
    ALL_SCRAPER_CDN_URL: str = "https://cdn.jsdelivr.net/gh/SamirWagle/Nepse-All-Scraper@main"

    # Flags
    ENABLE_LIVE_FALLBACK: bool = True
    CACHE_TTL_SECONDS: int = 300

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()