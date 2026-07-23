"""Application settings via pydantic-settings."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COLLECTOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Field(default=Path("data"))
    db_path: Path = Field(default=Path("data/jobs.db"))
    logs_dir: Path = Field(default=Path("data/logs"))
    companies_yaml: Path = Field(default=Path("config/companies.yaml"))

    # Polite-crawling defaults
    per_domain_concurrency: int = 2
    per_domain_interval_seconds: float = 1.0
    http_timeout_seconds: float = 30.0
    max_retries: int = 3

    # Collection runner
    runner_concurrency: int = 4
    consecutive_failure_threshold: int = 7

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"


def get_settings() -> Settings:
    return Settings()
