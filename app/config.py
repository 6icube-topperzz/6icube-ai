from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Server
    PORT: int = 5001
    APP_ENV: str = "development"

    # Database
    DATABASE_URL: str

    # LLM (demo: Groq)
    GROQ_API_KEY: str
    GROQ_MODEL: str = "llama-3.1-70b-versatile"

    # Voice
    SARVAM_API_KEY: str
    SARVAM_BASE_URL: str = "https://api.sarvam.ai"

    # AI4Bharat
    AI4BHARAT_API_KEY: str = ""
    AI4BHARAT_BASE_URL: str = "https://api.ai4bharat.org"

    # Redis (Upstash)
    UPSTASH_REDIS_URL: str
    UPSTASH_REDIS_TOKEN: str

    # Tutor session TTL
    VOICE_SESSION_TTL_SECONDS: int = 300   # 5 min
    TEXT_SESSION_TTL_SECONDS: int = 1800   # 30 min

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
