from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULTS = {
    "dev-download-signing-secret-change-me-before-production",
    "change-me-to-a-separate-download-signing-secret",
    "replace-with-strong-download-signing-secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Letterhead Studio"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    DOWNLOAD_SIGNING_SECRET: str = "dev-download-signing-secret-change-me-before-production"
    DOWNLOAD_LINK_TTL_SECONDS: int = 600

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    CORS_ORIGIN_REGEX: str = ""

    DATABASE_URL: str = "sqlite+pysqlite:///../storage/letterhead_studio.db"

    REDIS_URL: str = ""
    CELERY_BROKER_URL: str = "memory://"
    CELERY_RESULT_BACKEND: str = "cache+memory://"
    CELERY_TASK_ALWAYS_EAGER: bool = True

    STORAGE_ROOT: str = "../storage"

    MAX_UPLOAD_SIZE_MB: int = 50
    MAX_PDF_PAGES: int = 250
    PROCESSING_TIMEOUT_SECONDS: int = 120
    RETENTION_DAYS: int = 30

    LIBREOFFICE_PATH: str = ""
    FRONTEND_DIST_DIR: str = ""

    CLAMAV_ENABLED: bool = False
    CLAMAV_HOST: str = "clamav"
    CLAMAV_PORT: int = 3310

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        raw = v.strip()
        # Cloud providers such as Render supply postgres:// or postgresql://; force psycopg v3 driver.
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw

    @field_validator("CORS_ORIGINS")
    @classmethod
    def normalize_cors(cls, v: str) -> str:
        return v.strip()

    @field_validator("CORS_ORIGIN_REGEX")
    @classmethod
    def normalize_cors_regex(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        base = Path(self.STORAGE_ROOT)
        if not base.is_absolute():
            backend_dir = Path(__file__).resolve().parents[2]
            return (backend_dir / base).resolve()
        return base.resolve()

    @property
    def templates_dir(self) -> Path:
        return self.storage_path / "templates"

    @property
    def uploads_dir(self) -> Path:
        return self.storage_path / "uploads"

    @property
    def previews_dir(self) -> Path:
        return self.storage_path / "previews"

    @property
    def outputs_dir(self) -> Path:
        return self.storage_path / "outputs"

    @property
    def temporary_dir(self) -> Path:
        return self.storage_path / "temporary"

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def frontend_dist_path(self) -> Path | None:
        raw = self.FRONTEND_DIST_DIR.strip()
        if not raw:
            return None
        base = Path(raw)
        if not base.is_absolute():
            backend_dir = Path(__file__).resolve().parents[2]
            resolved = (backend_dir / base).resolve()
        else:
            resolved = base.resolve()
        return resolved if resolved.is_dir() else None

    def validate_production_secrets(self) -> None:
        if self.APP_ENV.lower() == "production":
            if (
                self.DOWNLOAD_SIGNING_SECRET in _INSECURE_DEFAULTS
                or len(self.DOWNLOAD_SIGNING_SECRET) < 32
            ):
                raise RuntimeError(
                    "Refusing to start in production with weak or default DOWNLOAD_SIGNING_SECRET."
                )

    def ensure_storage_dirs(self) -> None:
        for path in (
            self.storage_path,
            self.templates_dir,
            self.uploads_dir,
            self.previews_dir,
            self.outputs_dir,
            self.temporary_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_storage_dirs()
    return settings
