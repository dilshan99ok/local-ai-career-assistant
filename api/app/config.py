from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class ConfigurationError(RuntimeError):
    """Raised when v2 cannot safely use its configured data source."""


def _default_local_app_data() -> Path:
    value = os.getenv("LOCALAPPDATA")
    if value:
        return Path(value)
    return Path.home() / ".local" / "share"


def _resolved(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def _same_path(left: Path, right: Path) -> bool:
    left_resolved = _resolved(left)
    right_resolved = _resolved(right)
    if os.path.normcase(str(left_resolved)) == os.path.normcase(str(right_resolved)):
        return True
    if left_resolved.exists() and right_resolved.exists():
        try:
            return os.path.samefile(left_resolved, right_resolved)
        except OSError:
            return False
    return False


@dataclass(frozen=True)
class Settings:
    database_path: Path
    live_v1_database_path: Path
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

    @classmethod
    def from_environment(cls) -> "Settings":
        local = _default_local_app_data()
        database = Path(
            os.getenv("AIJA_V2_DB_PATH")
            or local / "AI Job Assistant v2" / "development.db"
        )
        live_v1 = Path(
            os.getenv("AIJA_V1_LIVE_DB_PATH")
            or local / "AI Career Assistant" / "career_intelligence.db"
        )
        origins = tuple(
            item.strip()
            for item in os.getenv("AIJA_V2_CORS_ORIGINS", "http://localhost:5173").split(",")
            if item.strip()
        )
        settings = cls(database, live_v1, origins)
        settings.validate()
        return settings

    def validate(self) -> None:
        if _same_path(self.database_path, self.live_v1_database_path):
            raise ConfigurationError(
                "Refusing to start: the v2 database resolves to the live v1 database."
            )
        if not _resolved(self.database_path).is_file():
            raise ConfigurationError(
                f"The configured v2 development database does not exist: {_resolved(self.database_path)}"
            )
