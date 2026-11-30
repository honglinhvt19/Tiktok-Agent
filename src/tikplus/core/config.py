"""Application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly typed runtime configuration for the TikPlus Modular Monolith."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["local", "test"] = "local"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"
    reporting_timezone: str = "UTC"

    database_url: str = "postgresql+psycopg://tikplus:tikplus@localhost:5432/tikplus"
    test_database_url: str = "postgresql+psycopg://tikplus:tikplus@localhost:5432/tikplus_test"

    min_significant_spend_usd: Decimal = Field(default=Decimal("100.00"))
    min_significant_spend_vnd: Decimal = Field(default=Decimal("2500000.00"))
    low_volume_min_conversions: int = 10
    manual_report_baseline_minutes: Decimal = Field(default=Decimal("45.00"))

    llm_provider: Literal["stub", "openai"] = "stub"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = "gpt-4o-mini"
    agent_max_steps: int = 6
    agent_timeout_seconds: int = 30

    mock_tiktok_base_url: str = "http://127.0.0.1:8000"
    fixtures_dir: Path = Path("fixtures")
    outbox_dir: Path = Path("outbox")

    seed_operator_id: str = "00000000-0000-4000-8000-000000000001"
    seed_operator_token: str = "dev-operator-token-change-me"
    seed_leader_id: str = "00000000-0000-4000-8000-000000000002"
    seed_leader_token: str = "dev-leader-token-change-me"

    def min_significant_spend_for(self, currency: str) -> Decimal:
        """Return the minimum spend threshold for low-volume checks in the given currency."""
        normalized = currency.upper()
        if normalized == "VND":
            return self.min_significant_spend_vnd
        return self.min_significant_spend_usd


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
