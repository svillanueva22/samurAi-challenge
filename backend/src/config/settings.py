from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 127.0.0.1, not localhost: on Windows localhost tries IPv6 first and the mock only
    # listens on IPv4, which delays every call to the mock.
    meli_api_url: str = "http://127.0.0.1:8080"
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

    # Dispatch rules are in Argentine time, whatever offset the marketplace sends.
    dispatch_timezone: str = "America/Argentina/Buenos_Aires"
    flex_cutoff: time = time(14, 0)  # self_service paid before this time ships the same day

    @field_validator("dispatch_timezone")
    @classmethod
    def _validate_dispatch_timezone(cls, value: str) -> str:
        # Fail at startup, not on the first paid order.
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Zona horaria desconocida: {value}") from exc
        return value
