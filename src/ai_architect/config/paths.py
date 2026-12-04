"""Path management for AI Architect projects and artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .settings import get_data_dir, get_temp_dir


class ProjectPaths:
    """Manages paths for a single project."""
    
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir.resolve()
        self._ensure_structure()
    
    def _ensure_structure(self) -> None:
        """Create project directory structure."""
        dirs = [
            self.project_dir,
            self.revisions_dir,
            self.artifacts_dir,
            self.temp_dir,
            self.backups_dir,
            self.cad_dir,
            self.drawings_dir,
            self.visualizations_dir,
            self.exports_dir,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
    
    @property
    def database_path(self) -> Path:
        """Main SQLite database file."""
        return self.project_dir / "project.sqlite"
    
    @property
    def revisions_dir(self) -> Path:
        """Directory for revision data (CAS/CGS JSON)."""
        return self.project_dir / "revisions"
    
    @property
    def artifacts_dir(self) -> Path:
        """Directory for published artifacts."""
        return self.project_dir / "artifacts"
    
    @property
    def temp_dir(self) -> Path:
        """Directory for temporary artifacts during publication."""
        return self.project_dir / "temp"
    
    @property
    def backups_dir(self) -> Path:
        """Directory for project backups."""
        return self.project_dir / "backups"
    
    @property
    def cad_dir(self) -> Path:
        """Directory for FreeCAD files."""
        return self.artifacts_dir / "cad"
    
    @property
    def drawings_dir(self) -> Path:
        """Directory for drawing exports."""
        return self.artifacts_dir / "drawings"
    
    @property
    def visualizations_dir(self) -> Path:
        """Directory for visualization images."""
        return self.artifacts_dir / "visualizations"
    
    @property
    def exports_dir(self) -> Path:
        """Directory for final exports."""
        return self.project_dir / "exports"
    
    def revision_dir(self, revision_id: str) -> Path:
        """Get directory for a specific revision."""
        return self.revisions_dir / revision_id
    
    def cas_path(self, revision_id: str) -> Path:
        """Get CAS file path for a revision."""
        return self.revision_dir(revision_id) / "cas.json"
    
    def cgs_path(self, revision_id: str) -> Path:
        """Get CGS file path for a revision."""
        return self.revision_dir(revision_id) / "cgs.json"
    
    def manifest_path(self, manifest_id: str) -> Path:
        """Get manifest file path."""
        return self.artifacts_dir / "manifests" / f"{manifest_id}.json"
    
    def artifact_path(self, revision_id: str, artifact_type: str, filename: str) -> Path:
        """Get artifact file path."""
        type_dir = self.artifacts_dir / artifact_type
        type_dir.mkdir(parents=True, exist_ok=True)
        return type_dir / f"{revision_id}_{filename}"
    
    def temp_artifact_path(self, artifact_type: str, filename: str) -> Path:
        """Get temporary artifact file path."""
        type_dir = self.temp_dir / artifact_type
        type_dir.mkdir(parents=True, exist_ok=True)
        return type_dir / filename
    
    def backup_path(self, backup_id: str) -> Path:
        """Get backup archive path."""
        return self.backups_dir / f"{backup_id}.zip"
    
    def fcstd_path(self, revision_id: str) -> Path:
        """Get FCStd file path for a revision."""
        return self.cad_dir / f"{revision_id}.fcstd"
    
    def drawing_path(self, revision_id: str, drawing_type: str, ext: str) -> Path:
        """Get drawing file path."""
        return self.drawings_dir / f"{revision_id}_{drawing_type}.{ext}"
    
    def visualization_path(self, revision_id: str, view_name: str, ext: str) -> Path:
        """Get visualization file path."""
        return self.visualizations_dir / f"{revision_id}_{view_name}.{ext}"


class GlobalPaths:
    """Manages global application paths."""
    
    def __init__(self):
        self.data_dir = get_data_dir()
        self.temp_dir = get_temp_dir()
        self._ensure_structure()
    
    def _ensure_structure(self) -> None:
        """Create global directory structure."""
        dirs = [
            self.data_dir,
            self.projects_dir,
            self.temp_dir,
            self.logs_dir,
            self.cache_dir,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
    
    @property
    def projects_dir(self) -> Path:
        """Directory containing all projects."""
        return self.data_dir / "projects"
    
    @property
    def logs_dir(self) -> Path:
        """Directory for log files."""
        return self.data_dir / "logs"
    
    @property
    def cache_dir(self) -> Path:
        """Directory for cached data."""
        return self.data_dir / "cache"
    
    def project_dir(self, project_name: str) -> Path:
        """Get project directory path."""
        return self.projects_dir / project_name
    
    def global_temp_path(self, prefix: str = "") -> Path:
        """Get a temporary file path in global temp dir."""
        import uuid
        name = f"{prefix}{uuid.uuid4().hex[:8]}"
        return self.temp_dir / name


# Singleton instances
_global_paths: Optional[GlobalPaths] = None


def get_global_paths() -> GlobalPaths:
    """Get global paths singleton."""
    global _global_paths
    if _global_paths is None:
        _global_paths = GlobalPaths()
    return _global_paths


def get_project_paths(project_name: str) -> ProjectPaths:
    """Get project paths for a project name."""
    global_paths = get_global_paths()
    return ProjectPaths(global_paths.project_dir(project_name))