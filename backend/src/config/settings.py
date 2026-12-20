from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    meli_api_url: str = "http://localhost:8080"
    meli_timeout_seconds: float = 5.0
    db_path: str = "meli.db"
