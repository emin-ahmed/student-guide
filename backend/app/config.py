"""Settings, read from environment variables (or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://guide:guide@localhost:5434/guide"
    test_database_url: str = "postgresql+psycopg://guide:guide@localhost:5434/guide_test"

    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-5-5"
    judge_model: str = "claude-haiku-5-5"
    ai_max_tokens: int = 16000  # thinking counts toward max_tokens (claude-api skill default)

    embedder_warmup: bool = True  # load the embedding model in the background at startup

    admin_api_key: str = "change-me"
    cors_origins: str = "http://localhost:3001"


settings = Settings()
