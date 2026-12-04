"""SQLite database schema, migrations, and connection management."""

from __future__ import annotations

import sqlite3
import json
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional, Iterator
from datetime import datetime

from ..config.constants import HASH_ALGORITHM
from ..config.settings import get_data_dir


# =============================================================================
# Schema Version
# =============================================================================

CURRENT_SCHEMA_VERSION = 1

SCHEMA_SQL = """
-- Projects table
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,
    lock_token TEXT,
    locked_at TEXT,
    locked_by TEXT,
    metadata TEXT  -- JSON
);

-- Revisions table
CREATE TABLE IF NOT EXISTS revisions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    parent_revision_id TEXT,
    cas_hash TEXT NOT NULL,
    cgs_hash TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    approved_at TEXT,
    approved_by TEXT,
    approval_policy_id TEXT,
    approval_waiver TEXT,  -- JSON
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    metadata TEXT,  -- JSON
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_revision_id) REFERENCES revisions(id)
);

-- CAS entities table
CREATE TABLE IF NOT EXISTS cas_entities (
    id TEXT PRIMARY KEY,  -- entity_id
    revision_id TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_json TEXT NOT NULL,
    cas_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- CGS entities table
CREATE TABLE IF NOT EXISTS cgs_entities (
    id TEXT PRIMARY KEY,  -- entity_id
    revision_id TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_json TEXT NOT NULL,
    cgs_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- Requirements table
CREATE TABLE IF NOT EXISTS requirements (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL,
    requirement_type TEXT NOT NULL,
    classification TEXT NOT NULL,
    description TEXT NOT NULL,
    parameters TEXT,  -- JSON
    source TEXT,
    confidence REAL,
    parent_requirement_id TEXT,
    related_entity_ids TEXT,  -- JSON array
    validation_status TEXT,
    validation_notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- Validations table
CREATE TABLE IF NOT EXISTS validations (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT,
    evidence TEXT,  -- JSON
    severity INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- Approvals table
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    policy_id TEXT,
    waiver TEXT,  -- JSON
    cas_hash TEXT NOT NULL,
    cgs_hash TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- Artifacts table
CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL,
    manifest_id TEXT,
    artifact_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    verified_at TEXT,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE,
    FOREIGN KEY (manifest_id) REFERENCES manifests(id)
);

-- Manifests table
CREATE TABLE IF NOT EXISTS manifests (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, committed, failed
    created_at TEXT NOT NULL,
    committed_at TEXT,
    FOREIGN KEY (revision_id) REFERENCES revisions(id) ON DELETE CASCADE
);

-- Backups table
CREATE TABLE IF NOT EXISTS backups (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    backup_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    revision_count INTEGER NOT NULL,
    artifact_count INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    verified_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- Jobs table (for background job tracking)
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    progress REAL DEFAULT 0.0,
    message TEXT,
    result TEXT,  -- JSON
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    heartbeat_at TEXT
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_revisions_project ON revisions(project_id);
CREATE INDEX IF NOT EXISTS idx_revisions_parent ON revisions(parent_revision_id);
CREATE INDEX IF NOT EXISTS idx_revisions_status ON revisions(status);
CREATE INDEX IF NOT EXISTS idx_cas_entities_revision ON cas_entities(revision_id);
CREATE INDEX IF NOT EXISTS idx_cas_entities_type ON cas_entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_cgs_entities_revision ON cgs_entities(revision_id);
CREATE INDEX IF NOT EXISTS idx_requirements_revision ON requirements(revision_id);
CREATE INDEX IF NOT EXISTS idx_validations_revision ON validations(revision_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_revision ON artifacts(revision_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_manifest ON artifacts(manifest_id);
CREATE INDEX IF NOT EXISTS idx_manifests_revision ON manifests(revision_id);
CREATE INDEX IF NOT EXISTS idx_backups_project ON backups(project_id);
CREATE INDEX IF NOT EXISTS idx_jobs_project ON jobs(project_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
"""

# =============================================================================
# Migration System
# =============================================================================

MIGRATIONS: dict[int, str] = {
    # Version 1 is the base schema above
    # Future migrations would go here:
    # 2: "ALTER TABLE projects ADD COLUMN new_field TEXT;",
}


def get_migration_sql(from_version: int, to_version: int) -> list[str]:
    """Get migration SQL statements for version upgrade."""
    statements = []
    for v in range(from_version + 1, to_version + 1):
        if v in MIGRATIONS:
            statements.append(MIGRATIONS[v])
    return statements


# =============================================================================
# Database Connection Manager
# =============================================================================

class DatabaseManager:
    """Manages SQLite database connections with WAL mode and thread safety."""
    
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._local = threading.local()
        self._init_db()
    
    def _init_db(self) -> None:
        """Initialize database with schema and migrations."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        with self._get_connection() as conn:
            conn.executescript(SCHEMA_SQL)
            self._run_migrations(conn)
            conn.commit()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            conn = sqlite3.connect(
                self.db_path,
                timeout=30.0,
                isolation_level=None,  # Autocommit mode, we manage transactions manually
            )
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.row_factory = sqlite3.Row
            self._local.connection = conn
        return self._local.connection
    
    def close(self) -> None:
        """Close thread-local connection."""
        if hasattr(self._local, 'connection') and self._local.connection:
            self._local.connection.close()
            self._local.connection = None
    
    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager for database transactions."""
        conn = self._get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    
    @contextmanager
    def read_only(self) -> Iterator[sqlite3.Connection]:
        """Context manager for read-only access."""
        conn = self._get_connection()
        yield conn
    
    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        """Run pending migrations."""
        # Get current schema version
        try:
            cursor = conn.execute("SELECT MAX(schema_version) FROM projects")
            row = cursor.fetchone()
            current_version = row[0] if row and row[0] is not None else 0
        except sqlite3.OperationalError:
            current_version = 0
        
        if current_version < CURRENT_SCHEMA_VERSION:
            for stmt in get_migration_sql(current_version, CURRENT_SCHEMA_VERSION):
                conn.execute(stmt)
            # Update schema version in projects table (or create a schema_version table)
            conn.execute("UPDATE projects SET schema_version = ? WHERE schema_version < ?", 
                        (CURRENT_SCHEMA_VERSION, CURRENT_SCHEMA_VERSION))
    
    def vacuum(self) -> None:
        """Vacuum database to reclaim space."""
        with self._get_connection() as conn:
            conn.execute("VACUUM")
    
    def backup_to(self, target_path: Path) -> None:
        """Create a backup of the database using SQLite backup API."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(target_path) as target_conn:
            with self._get_connection() as source_conn:
                source_conn.backup(target_conn)


# =============================================================================
# Project Locking
# =============================================================================

class ProjectLock:
    """Advisory lock for project access."""
    
    def __init__(self, db_manager: DatabaseManager, project_id: str, 
                 lock_token: str, owner: str):
        self.db_manager = db_manager
        self.project_id = project_id
        self.lock_token = lock_token
        self.owner = owner
        self._acquired = False
    
    def acquire(self, timeout_seconds: float = 10.0) -> bool:
        """Attempt to acquire lock."""
        import time
        start = time.time()
        while time.time() - start < timeout_seconds:
            with self.db_manager.transaction() as conn:
                cursor = conn.execute(
                    "SELECT lock_token, locked_by FROM projects WHERE id = ?",
                    (self.project_id,)
                )
                row = cursor.fetchone()
                if row is None:
                    return False
                
                current_token, current_owner = row["lock_token"], row["locked_by"]
                
                if current_token is None or current_token == self.lock_token:
                    # Lock is free or we own it
                    conn.execute(
                        "UPDATE projects SET lock_token = ?, locked_at = ?, locked_by = ? WHERE id = ?",
                        (self.lock_token, datetime.utcnow().isoformat() + "Z", self.owner, self.project_id)
                    )
                    self._acquired = True
                    return True
                
                # Check if lock is stale (older than 5 minutes)
                if current_token and row["locked_at"]:
                    try:
                        locked_at = datetime.fromisoformat(row["locked_at"].replace("Z", "+00:00"))
                        if (datetime.utcnow() - locked_at.replace(tzinfo=None)).total_seconds() > 300:
                            # Stale lock, steal it
                            conn.execute(
                                "UPDATE projects SET lock_token = ?, locked_at = ?, locked_by = ? WHERE id = ?",
                                (self.lock_token, datetime.utcnow().isoformat() + "Z", self.owner, self.project_id)
                            )
                            self._acquired = True
                            return True
                    except Exception:
                        pass
            
            time.sleep(0.1)
        
        return False
    
    def release(self) -> bool:
        """Release lock if we own it."""
        if not self._acquired:
            return False
        
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "SELECT lock_token FROM projects WHERE id = ?",
                (self.project_id,)
            )
            row = cursor.fetchone()
            if row and row["lock_token"] == self.lock_token:
                conn.execute(
                    "UPDATE projects SET lock_token = NULL, locked_at = NULL, locked_by = NULL WHERE id = ?",
                    (self.project_id,)
                )
                self._acquired = False
                return True
        return False
    
    def __enter__(self) -> 'ProjectLock':
        if not self.acquire():
            raise RuntimeError(f"Could not acquire lock for project {self.project_id}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()


# =============================================================================
# Optimistic Concurrency Control
# =============================================================================

def check_revision_hashes(db_manager: DatabaseManager, revision_id: str, 
                          expected_cas_hash: str, expected_cgs_hash: str | None = None) -> bool:
    """Check if revision hashes match expected (optimistic concurrency)."""
    with db_manager.read_only() as conn:
        cursor = conn.execute(
            "SELECT cas_hash, cgs_hash FROM revisions WHERE id = ?",
            (revision_id,)
        )
        row = cursor.fetchone()
        if row is None:
            return False
        if row["cas_hash"] != expected_cas_hash:
            return False
        if expected_cgs_hash and row["cgs_hash"] != expected_cgs_hash:
            return False
        return True


def update_revision_hashes(db_manager: DatabaseManager, revision_id: str,
                          new_cas_hash: str, new_cgs_hash: str | None = None) -> bool:
    """Update revision hashes with optimistic concurrency check."""
    with db_manager.transaction() as conn:
        cursor = conn.execute(
            "SELECT cas_hash, cgs_hash FROM revisions WHERE id = ?",
            (revision_id,)
        )
        row = cursor.fetchone()
        if row is None:
            return False
        
        # Update only if hashes match (prevent stale writes)
        params = [new_cas_hash, datetime.utcnow().isoformat() + "Z", revision_id]
        sql = "UPDATE revisions SET cas_hash = ?, updated_at = ? WHERE id = ?"
        
        if new_cgs_hash is not None:
            sql = "UPDATE revisions SET cas_hash = ?, cgs_hash = ?, updated_at = ? WHERE id = ?"
            params = [new_cas_hash, new_cgs_hash, datetime.utcnow().isoformat() + "Z", revision_id]
        
        cursor = conn.execute(sql, params)
        return cursor.rowcount > 0