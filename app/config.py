from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "dev"
    app_name: str = "YojanaBot"
    log_level: str = "INFO"

    database_path: str = "./yojanabot.db"
    chroma_path: str = "./chroma_store"
    schemes_path: str = "./data/schemes"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"

    backend_base_url: str = "http://localhost:8000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
