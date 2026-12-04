"""Application settings management."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .constants import (
    APPLICATION_NAME,
    APPLICATION_ORGANIZATION,
    SETTINGS_VERSION,
    SOLVER_DEFAULT_TIMEOUT_SECONDS,
    FREECAD_COMMAND_TIMEOUT_SECONDS,
    DEFAULT_DRAWING_SCALE,
    TEMP_ARTIFACT_MAX_AGE_HOURS,
    STALE_JOB_HEARTBEAT_THRESHOLD_SECONDS,
)


class SolverSettings(BaseModel):
    """Constraint solver settings."""
    timeout_seconds: int = Field(default=SOLVER_DEFAULT_TIMEOUT_SECONDS, ge=1, le=300)
    deterministic_seed: int = Field(default=42)
    enable_incremental: bool = True
    max_candidates: int = Field(default=10, ge=1, le=100)


class FreeCADSettings(BaseModel):
    """FreeCAD integration settings."""
    executable_path: str = Field(default="freecad")
    command_timeout_seconds: int = Field(default=FREECAD_COMMAND_TIMEOUT_SECONDS, ge=10, le=600)
    heartbeat_interval_seconds: int = Field(default=30, ge=5, le=120)
    max_restarts: int = Field(default=3, ge=0, le=10)
    use_headless: bool = True


class DrawingSettings(BaseModel):
    """Drawing generation settings."""
    default_scale: int = Field(default=DEFAULT_DRAWING_SCALE)
    line_weight_thin: float = 0.13
    line_weight_medium: float = 0.25
    line_weight_thick: float = 0.50
    line_weight_very_thick: float = 0.70
    font_family: str = "DejaVu Sans"
    font_size_mm: float = 2.5


class AISettings(BaseModel):
    """AI provider settings."""
    default_provider: str = "mock"
    request_timeout_seconds: int = 60
    max_retries: int = 3
    enable_logging: bool = True
    redact_secrets: bool = True


class SecuritySettings(BaseModel):
    """Security settings."""
    max_file_size_mb: int = 500
    allowed_import_extensions: list[str] = Field(default_factory=lambda: [".gltf", ".glb", ".obj", ".step", ".stp", ".fcstd"])
    allowed_export_extensions: list[str] = Field(default_factory=lambda: [".pdf", ".dxf", ".fcstd", ".png", ".jpg"])
    temp_dir: str | None = None  # None = system default
    enable_path_validation: bool = True


class BackupSettings(BaseModel):
    """Backup settings."""
    auto_backup_interval_hours: int = 24
    max_backups: int = 10
    verify_on_create: bool = True
    compression_level: int = 6


class UISettings(BaseModel):
    """UI settings."""
    theme: str = "system"  # system, light, dark
    language: str = "en"
    show_grid: bool = True
    grid_snap_mm: float = 100.0
    auto_save_interval_seconds: int = 300


class Settings(BaseSettings):
    """Main application settings."""
    model_config = SettingsConfigDict(
        env_prefix="AI_ARCHITECT_",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    version: int = SETTINGS_VERSION
    solver: SolverSettings = Field(default_factory=SolverSettings)
    freecad: FreeCADSettings = Field(default_factory=FreeCADSettings)
    drawing: DrawingSettings = Field(default_factory=DrawingSettings)
    ai: AISettings = Field(default_factory=AISettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    backup: BackupSettings = Field(default_factory=BackupSettings)
    ui: UISettings = Field(default_factory=UISettings)

    # Runtime state (not persisted)
    _settings_path: Path | None = None

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Load settings from file or create defaults."""
        if path is None:
            path = get_settings_path()
        
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            settings = cls(**data)
        else:
            settings = cls()
        
        settings._settings_path = path
        return settings

    def save(self, path: Path | None = None) -> None:
        """Save settings to file."""
        if path is None:
            path = self._settings_path or get_settings_path()
        
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json")
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        self._settings_path = path

    def reset_to_defaults(self) -> None:
        """Reset all settings to defaults."""
        default = Settings()
        self.solver = default.solver
        self.freecad = default.freecad
        self.drawing = default.drawing
        self.ai = default.ai
        self.security = default.security
        self.backup = default.backup
        self.ui = default.ui


def get_settings_path() -> Path:
    """Get the platform-appropriate settings file path."""
    import platform
    system = platform.system()
    
    if system == "Windows":
        base = Path.home() / "AppData" / "Local" / APPLICATION_ORGANIZATION
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support" / APPLICATION_ORGANIZATION
    else:  # Linux and others
        base = Path.home() / ".config" / APPLICATION_ORGANIZATION.lower()
    
    return base / "settings.json"


def get_data_dir() -> Path:
    """Get the platform-appropriate data directory."""
    import platform
    system = platform.system()
    
    if system == "Windows":
        base = Path.home() / "AppData" / "Local" / APPLICATION_ORGANIZATION
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support" / APPLICATION_ORGANIZATION
    else:
        base = Path.home() / ".local" / "share" / APPLICATION_ORGANIZATION.lower()
    
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_temp_dir() -> Path:
    """Get a secure temporary directory for the application."""
    import tempfile
    import os
    
    # Use /tmp/ai_arc_XXXXXX on Linux, respecting TMPDIR
    base = Path(os.environ.get("TMPDIR", "/tmp"))
    temp_dir = base / f"ai_arc_{os.getpid()}"
    temp_dir.mkdir(mode=0o700, exist_ok=True)
    return temp_dir


def get_security_settings() -> SecuritySettings:
    """Get security settings from loaded settings."""
    settings = Settings.load()
    return settings.security