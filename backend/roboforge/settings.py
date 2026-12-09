"""Settings from env vars only (CLAUDE.md rule 7: secrets never in files)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    postgres_user: str = "roboforge"
    postgres_password: str = ""
    postgres_db: str = "roboforge"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    database_url: str | None = None  # full URL overrides the parts above (tests: sqlite)
    roboforge_config_dir: Path = Path(__file__).resolve().parents[2] / "config"
    roboforge_flags: str = ""  # comma-separated flags turned ON for this run only

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
