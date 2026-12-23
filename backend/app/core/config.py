"""Application settings loaded from environment variables and backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:4173,http://127.0.0.1:4173,"
    "http://localhost:3000,http://127.0.0.1:3000"
)


class Settings(BaseSettings):
    """Runtime configuration. All variables use the REPOPILOT_ prefix."""

    model_config = SettingsConfigDict(
        env_prefix="REPOPILOT_",
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = BACKEND_DIR / "data"
    allowed_origins: str = DEFAULT_ORIGINS
    api_token: str | None = None
    max_scan_file_bytes: int = 1_000_000
    max_scan_files: int = 20_000
    max_history_commits: int = 200

    @property
    def allowed_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def database_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'repopilot.db').as_posix()}"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    return settings


def reset_settings_cache() -> None:
    """Clear the cached settings (used by tests after changing the environment)."""
    get_settings.cache_clear()
