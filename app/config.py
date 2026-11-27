from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    USE_IN_MEMORY_FALLBACK: bool = True
    MYSQL_URL: str = "mysql+aiomysql://root:root@localhost:3306/digitap"
    MONGO_URL: str = "mongodb://localhost:27017"
    MONGO_DB: str = "digitap"
    REDIS_URL: str = "redis://localhost:6379/0"
    API_KEY: str = "dtp_live_test_key_99"
    RATE_LIMIT: int = 15
    RATE_WINDOW: int = 60
    IDEMPOTENCY_TTL: int = 86400
    WEBHOOK_SECRET: str = "whsec_test_secret"


@lru_cache
def get_settings() -> Settings:
    return Settings()
