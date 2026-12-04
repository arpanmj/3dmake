"""Backup and restore system for AI Architect projects."""

from __future__ import annotations

import json
import hashlib
import shutil
import zipfile
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from .database import DatabaseManager
from .repository import (
    ProjectRepository, RevisionRepository, ManifestRepository,
    ArtifactRepository
)
from ..config.paths import ProjectPaths
from ..core.hashing import compute_file_hash
from ..config.constants import HASH_ALGORITHM


class BackupRepository:
    """Repository for backup records."""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def create_record(self, project_id: str, backup_path: Path, sha256: str,
                      size_bytes: int, revision_count: int, artifact_count: int) -> str:
        """Create backup record."""
        backup_id = str(uuid4())
        now = datetime.utcnow().isoformat() + "Z"
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO backups (id, project_id, backup_path, sha256, size_bytes,
                   revision_count, artifact_count, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (backup_id, project_id, str(backup_path), sha256, size_bytes,
                 revision_count, artifact_count, now)
            )
        
        return backup_id
    
    def verify_record(self, backup_id: str) -> bool:
        """Mark backup as verified."""
        now = datetime.utcnow().isoformat() + "Z"
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE backups SET verified_at = ? WHERE id = ?",
                (now, backup_id)
            )
            return cursor.rowcount > 0
    
    def list_backups(self, project_id: str) -> list[dict]:
        """List all backups for a project."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM backups WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def get_latest(self, project_id: str) -> dict | None:
        """Get latest backup for project."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM backups WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None


class BackupManager:
    """Manages project backups."""
    
    def __init__(self, db_manager: DatabaseManager, project_paths: ProjectPaths):
        self.db = db_manager
        self.paths = project_paths
        self.backup_repo = BackupRepository(db_manager)
        self.project_repo = ProjectRepository(db_manager)
        self.revision_repo = RevisionRepository(db_manager)
        self.manifest_repo = ManifestRepository(db_manager)
        self.artifact_repo = ArtifactRepository(db_manager)
    
    def create_backup(self, project_id: str, backup_dir: Path | None = None) -> tuple[str, Path]:
        """Create a complete project backup.
        
        Returns (backup_id, backup_path).
        """
        if backup_dir is None:
            backup_dir = self.paths.backups_dir
        
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_id = str(uuid4())
        backup_path = backup_dir / f"{backup_id}.zip"
        
        # Collect all files to backup
        files_to_backup = []
        
        # 1. Database
        files_to_backup.append(("project.sqlite", self.paths.database_path))
        
        # 2. All revision directories
        if self.paths.revisions_dir.exists():
            for rev_dir in self.paths.revisions_dir.iterdir():
                if rev_dir.is_dir():
                    for file in rev_dir.rglob("*"):
                        if file.is_file():
                            rel_path = file.relative_to(self.paths.project_dir)
                            files_to_backup.append((str(rel_path), file))
        
        # 3. All artifact directories
        if self.paths.artifacts_dir.exists():
            for artifact_dir in self.paths.artifacts_dir.rglob("*"):
                if artifact_dir.is_file():
                    rel_path = artifact_dir.relative_to(self.paths.project_dir)
                    files_to_backup.append((str(rel_path), artifact_dir))
        
        # 4. Exports (optional)
        if self.paths.exports_dir.exists():
            for export_file in self.paths.exports_dir.rglob("*"):
                if export_file.is_file():
                    rel_path = export_file.relative_to(self.paths.project_dir)
                    files_to_backup.append((str(rel_path), export_file))
        
        # Create zip archive
        with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for arcname, filepath in files_to_backup:
                if filepath.exists():
                    zf.write(filepath, arcname)
        
        # Compute hash and size
        sha256 = compute_file_hash(backup_path)
        size_bytes = backup_path.stat().st_size
        
        # Count revisions and artifacts
        revisions = self.revision_repo.list_revisions(project_id)
        artifacts_count = 0
        for rev in revisions:
            artifacts = self.artifact_repo.get_for_revision(rev["id"])
            artifacts_count += len(artifacts)
        
        # Create backup record
        self.backup_repo.create_record(
            project_id, backup_path, sha256, size_bytes,
            len(revisions), artifacts_count
        )
        
        return backup_id, backup_path
    
    def verify_backup(self, backup_id: str) -> tuple[bool, list[str]]:
        """Verify backup integrity."""
        errors = []
        
        # Get backup record
        backups = self.backup_repo.list_backups("")
        backup_record = None
        for b in backups:
            if b["id"] == backup_id:
                backup_record = b
                break
        
        if not backup_record:
            return False, [f"Backup {backup_id} not found in database"]
        
        backup_path = Path(backup_record["backup_path"])
        if not backup_path.exists():
            return False, [f"Backup file not found: {backup_path}"]
        
        # Verify hash
        actual_hash = compute_file_hash(backup_path)
        if actual_hash != backup_record["sha256"]:
            errors.append(f"Backup hash mismatch: expected {backup_record['sha256']}, got {actual_hash}")
        
        # Verify zip integrity
        try:
            with zipfile.ZipFile(backup_path, "r") as zf:
                bad_file = zf.testzip()
                if bad_file:
                    errors.append(f"Corrupt file in backup: {bad_file}")
                
                # Verify all expected files present
                expected_files = {"project.sqlite"}
                for name in zf.namelist():
                    if name.endswith(".json") or name.endswith(".fcstd") or name.endswith(".pdf") or name.endswith(".dxf"):
                        expected_files.add(name)
                
                for expected in expected_files:
                    if expected not in zf.namelist():
                        errors.append(f"Missing expected file in backup: {expected}")
        
        except zipfile.BadZipFile:
            errors.append("Backup is not a valid zip file")
        
        if not errors:
            self.backup_repo.verify_record(backup_id)
        
        return len(errors) == 0, errors
    
    def list_backups(self, project_id: str) -> list[dict]:
        """List all backups for a project."""
        return self.backup_repo.list_backups(project_id)
    
    def cleanup_old_backups(self, project_id: str, max_backups: int = 10) -> int:
        """Remove old backups beyond max_backups limit."""
        backups = self.backup_repo.list_backups(project_id)
        if len(backups) <= max_backups:
            return 0
        
        removed = 0
        for backup in backups[max_backups:]:
            backup_path = Path(backup["backup_path"])
            if backup_path.exists():
                backup_path.unlink()
            # Note: We don't delete the backup record from DB for audit trail
            removed += 1
        
        return removed


class RestoreManager:
    """Manages project restoration from backups."""
    
    def __init__(self, db_manager: DatabaseManager, project_paths: ProjectPaths):
        self.db = db_manager
        self.paths = project_paths
        self.backup_repo = BackupRepository(db_manager)
    
    def restore_backup(self, backup_id: str, target_dir: Path | None = None,
                       verify_first: bool = True) -> tuple[bool, list[str]]:
        """Restore project from backup.
        
        Returns (success, errors).
        """
        errors = []
        
        # Get backup record
        backups = self.backup_repo.list_backups("")
        backup_record = None
        for b in backups:
            if b["id"] == backup_id:
                backup_record = b
                break
        
        if not backup_record:
            return False, [f"Backup {backup_id} not found"]
        
        backup_path = Path(backup_record["backup_path"])
        if not backup_path.exists():
            return False, [f"Backup file not found: {backup_path}"]
        
        # Verify first if requested
        if verify_first:
            valid, verify_errors = self.verify_backup(backup_id)
            if not valid:
                return False, verify_errors
        
        # Determine target directory
        if target_dir is None:
            target_dir = self.paths.project_dir
        
        # Backup current state first (safety)
        if target_dir.exists():
            safety_backup = target_dir.parent / f"{target_dir.name}_pre_restore_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
            try:
                shutil.copytree(target_dir, safety_backup)
            except Exception as e:
                errors.append(f"Warning: Could not create safety backup: {e}")
        
        # Clear target directory
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        
        # Extract backup
        try:
            with zipfile.ZipFile(backup_path, "r") as zf:
                zf.extractall(target_dir)
        except Exception as e:
            return False, [f"Failed to extract backup: {e}"]
        
        # Verify extracted database
        db_path = target_dir / "project.sqlite"
        if not db_path.exists():
            return False, ["Restored database not found"]
        
        # Verify database integrity
        try:
            test_conn = DatabaseManager(db_path)
            test_conn.close()
        except Exception as e:
            errors.append(f"Restored database is corrupt: {e}")
        
        return len(errors) == 0, errors
    
    def verify_backup(self, backup_id: str) -> tuple[bool, list[str]]:
        """Verify backup without restoring."""
        backup_manager = BackupManager(self.db, self.paths)
        return backup_manager.verify_backup(backup_id)


class RecoveryManager:
    """Manages crash recovery and data integrity."""
    
    def __init__(self, db_manager: DatabaseManager, project_paths: ProjectPaths):
        self.db = db_manager
        self.paths = project_paths
        self.manifest_repo = ManifestRepository(db_manager)
        self.artifact_repo = ArtifactRepository(db_manager)
    
    def scan_integrity(self) -> dict[str, list[str]]:
        """Scan project for integrity issues.
        
        Returns dict of issue_type -> list of error messages.
        """
        issues = {
            "missing_revision_files": [],
            "missing_artifact_files": [],
            "hash_mismatches": [],
            "orphaned_temp_files": [],
            "stale_manifests": [],
            "database_issues": [],
        }
        
        # Check revisions
        with self.db.read_only() as conn:
            cursor = conn.execute("SELECT id FROM revisions")
            for row in cursor.fetchall():
                rev_id = row["id"]
                
                # Check CAS file
                cas_path = self.paths.cas_path(rev_id)
                if not cas_path.exists():
                    issues["missing_revision_files"].append(f"Missing CAS: {cas_path}")
                
                # Check CGS file
                cgs_path = self.paths.cgs_path(rev_id)
                if not cgs_path.exists():
                    issues["missing_revision_files"].append(f"Missing CGS: {cgs_path}")
        
        # Check artifacts
        valid, hash_errors = self.artifact_repo.verify_all("")
        if not valid:
            issues["hash_mismatches"].extend(hash_errors)
        
        # Check temp files
        if self.paths.temp_dir.exists():
            cutoff = datetime.utcnow() - timedelta(hours=24)
            for temp_file in self.paths.temp_dir.rglob("*"):
                if temp_file.is_file():
                    mtime = datetime.fromtimestamp(temp_file.stat().st_mtime)
                    if mtime < cutoff:
                        issues["orphaned_temp_files"].append(str(temp_file))
        
        # Check stale manifests
        stale_manifests = self.manifest_repo.find_pending(older_than_hours=1)
        for m in stale_manifests:
            issues["stale_manifests"].append(f"Stale manifest: {m['id']}")
        
        return issues
    
    def cleanup_orphaned_temp(self) -> int:
        """Clean up orphaned temporary files older than 24 hours."""
        cleaned = 0
        if self.paths.temp_dir.exists():
            cutoff = datetime.utcnow() - timedelta(hours=24)
            for temp_file in self.paths.temp_dir.rglob("*"):
                if temp_file.is_file():
                    mtime = datetime.fromtimestamp(temp_file.stat().st_mtime)
                    if mtime < cutoff:
                        try:
                            temp_file.unlink()
                            cleaned += 1
                        except Exception:
                            pass
        return cleaned
    
    def recover_stale_manifests(self) -> tuple[int, list[str]]:
        """Attempt to recover stale manifests."""
        recovered = 0
        errors = []
        
        stale_manifests = self.manifest_repo.find_pending(older_than_hours=1)
        
        for manifest_data in stale_manifests:
            try:
                manifest_json = manifest_data["manifest_json"]
                artifacts = manifest_json.get("artifacts", [])
                
                # Check if all artifacts exist
                all_exist = True
                for artifact in artifacts:
                    if not Path(artifact["file_path"]).exists():
                        all_exist = False
                        break
                
                if all_exist:
                    # Commit the manifest
                    with self.db.transaction() as conn:
                        conn.execute(
                            "UPDATE manifests SET status = ?, committed_at = ? WHERE id = ?",
                            ("committed", datetime.utcnow().isoformat() + "Z", manifest_data["id"])
                        )
                        for artifact in artifacts:
                            conn.execute(
                                "UPDATE artifacts SET manifest_id = ?, verified_at = ? WHERE id = ?",
                                (manifest_data["id"], datetime.utcnow().isoformat() + "Z", artifact["artifact_id"])
                            )
                    recovered += 1
                else:
                    # Mark as failed
                    with self.db.transaction() as conn:
                        conn.execute(
                            "UPDATE manifests SET status = ? WHERE id = ?",
                            ("failed", manifest_data["id"])
                        )
                    errors.append(f"Manifest {manifest_data['id']} marked failed (missing artifacts)")
                    
            except Exception as e:
                errors.append(f"Failed to recover manifest {manifest_data['id']}: {e}")
        
        return recovered, errors
    
    def full_recovery(self) -> dict[str, Any]:
        """Run full recovery process."""
        results = {
            "integrity_scan": self.scan_integrity(),
            "temp_cleaned": self.cleanup_orphaned_temp(),
            "manifests_recovered": 0,
            "recovery_errors": [],
        }
        
        recovered, errors = self.recover_stale_manifests()
        results["manifests_recovered"] = recovered
        results["recovery_errors"] = errors
        
        return results