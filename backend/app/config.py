import os
import tempfile
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Open in... API"
    storage_dir: str = os.path.join(tempfile.gettempdir(), "open_in_storage")
    max_file_size_bytes: int = 100 * 1024 * 1024  # 100 MB
    file_ttl_seconds: int = 3600  # ~1 hour auto-delete
    cleanup_interval_seconds: int = 300  # run cleanup every 5 minutes
    rate_limit_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("RATE_LIMIT_ENABLED", "OPENIN_RATE_LIMIT_ENABLED"),
    )
    rate_limit_per_minute: int = Field(
        default=60,
        validation_alias=AliasChoices("RATE_LIMIT_PER_MINUTE", "OPENIN_RATE_LIMIT_PER_MINUTE"),
    )
    job_timeout_seconds: float = 120.0
    redis_url: str | None = None  # optional; falls back to in-memory queue

    class Config:
        env_prefix = "OPENIN_"


settings = Settings()
os.makedirs(settings.storage_dir, exist_ok=True)
