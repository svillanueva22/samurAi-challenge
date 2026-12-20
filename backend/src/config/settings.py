from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    meli_api_url: str = "http://localhost:8080"
    meli_timeout_seconds: float = Field(default=5.0, gt=0)
    db_path: str = "meli.db"
    items_file_path: Path = Path("../meli-challenge-fixtures/items.json")
    stock_file_path: Path = Path("../meli-challenge-fixtures/stock.json")

    # No default: a wrong seller id would silently ignore every notification.
    seller_id: int

    worker_poll_interval_seconds: float = Field(default=1.0, gt=0)
    notification_max_attempts: int = Field(default=5, ge=1)
    notification_retry_base_seconds: float = Field(default=2.0, gt=0)
    notification_lease_seconds: float = Field(default=30.0, gt=0)
