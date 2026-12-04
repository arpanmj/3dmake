"""Repository layer for data access."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .database import DatabaseManager, ProjectLock, check_revision_hashes, update_revision_hashes
from ..core.entities import (
    CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    SpaceEntity, WallEntity, OpeningEntity, RelationshipEntity, ConstraintEntity,
    RequirementEntity, EntityType, RevisionStatus, ValidationStatus
)
from ..core.hashing import hash_cas, hash_cgs
from ..config.constants import HASH_ALGORITHM


# =============================================================================
# Base Repository
# =============================================================================

class BaseRepository:
    """Base class for repositories."""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def _generate_id(self) -> str:
        return str(uuid.uuid4())
    
    def _now_iso(self) -> str:
        return datetime.utcnow().isoformat() + "Z"


# =============================================================================
# Project Repository
# =============================================================================

class ProjectRepository(BaseRepository):
    """Repository for project management."""
    
    def create(self, name: str, description: str = "", metadata: dict | None = None) -> ProjectEntity:
        """Create a new project."""
        project_id = self._generate_id()
        now = self._now_iso()
        
        project = ProjectEntity(
            id=project_id,
            entity_type=EntityType.PROJECT,
            revision_id="",
            name=name,
            description=description,
            metadata=metadata or {},
        )
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO projects (id, name, description, created_at, updated_at, schema_version, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (project_id, name, description, now, now, 1, json.dumps(metadata or {}))
            )
        
        return project
    
    def get(self, project_id: str) -> ProjectEntity | None:
        """Get project by ID."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM projects WHERE id = ?",
                (project_id,)
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return ProjectEntity(
                id=row["id"],
                entity_type=EntityType.PROJECT,
                revision_id="",
                name=row["name"],
                description=row["description"] or "",
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
            )
    
    def list_all(self) -> list[ProjectEntity]:
        """List all projects."""
        with self.db.read_only() as conn:
            cursor = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC")
            return [
                ProjectEntity(
                    id=row["id"],
                    entity_type=EntityType.PROJECT,
                    revision_id="",
                    name=row["name"],
                    description=row["description"] or "",
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                )
                for row in cursor.fetchall()
            ]
    
    def update(self, project: ProjectEntity) -> bool:
        """Update project metadata."""
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE projects SET name = ?, description = ?, metadata = ?, updated_at = ? WHERE id = ?",
                (project.name, project.description, json.dumps(project.metadata), self._now_iso(), project.id)
            )
            return cursor.rowcount > 0
    
    def delete(self, project_id: str) -> bool:
        """Delete project and all associated data (CASCADE)."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cursor.rowcount > 0
    
    def acquire_lock(self, project_id: str, lock_token: str, owner: str) -> ProjectLock:
        """Acquire project lock."""
        lock = ProjectLock(self.db, project_id, lock_token, owner)
        if not lock.acquire():
            raise RuntimeError(f"Could not acquire lock for project {project_id}")
        return lock


# =============================================================================
# Revision Repository
# =============================================================================

class RevisionRepository(BaseRepository):
    """Repository for revision management."""
    
    def create(self, project_id: str, parent_revision_id: str | None,
               cas_hash: str, cgs_hash: str | None = None,
               status: RevisionStatus = RevisionStatus.DRAFT,
               metadata: dict | None = None) -> str:
        """Create a new revision."""
        revision_id = self._generate_id()
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO revisions (id, project_id, parent_revision_id, cas_hash, cgs_hash, 
                   status, created_at, updated_at, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (revision_id, project_id, parent_revision_id, cas_hash, cgs_hash,
                 status.value, now, now, json.dumps(metadata or {}))
            )
        
        return revision_id
    
    def get(self, revision_id: str) -> dict | None:
        """Get revision by ID."""
        with self.db.read_only() as conn:
            cursor = conn.execute("SELECT * FROM revisions WHERE id = ?", (revision_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return dict(row)
    
    def get_latest(self, project_id: str, status: RevisionStatus | None = None) -> dict | None:
        """Get latest revision for project."""
        with self.db.read_only() as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? AND status = ? ORDER BY created_at DESC LIMIT 1",
                    (project_id, status.value)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                    (project_id,)
                )
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def list_revisions(self, project_id: str, status: RevisionStatus | None = None) -> list[dict]:
        """List all revisions for project."""
        with self.db.read_only() as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? AND status = ? ORDER BY created_at DESC",
                    (project_id, status.value)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,)
                )
            return [dict(row) for row in cursor.fetchall()]
    
    def update_status(self, revision_id: str, status: RevisionStatus, 
                      approved_by: str | None = None, policy_id: str | None = None,
                      waiver: dict | None = None) -> bool:
        """Update revision status (e.g., to APPROVED)."""
        now = self._now_iso()
        with self.db.transaction() as conn:
            if status == RevisionStatus.APPROVED:
                cursor = conn.execute(
                    """UPDATE revisions SET status = ?, approved_at = ?, approved_by = ?, 
                       approval_policy_id = ?, approval_waiver = ?, updated_at = ? WHERE id = ?""",
                    (status.value, now, approved_by, policy_id, json.dumps(waiver or {}), now, revision_id)
                )
            else:
                cursor = conn.execute(
                    "UPDATE revisions SET status = ?, updated_at = ? WHERE id = ?",
                    (status.value, now, revision_id)
                )
            return cursor.rowcount > 0
    
    def update_hashes(self, revision_id: str, expected_cas_hash: str, 
                      new_cas_hash: str, new_cgs_hash: str | None = None) -> bool:
        """Update revision hashes with optimistic concurrency."""
        return update_revision_hashes(self.db, revision_id, expected_cas_hash, new_cas_hash, new_cgs_hash)
    
    def verify_hashes(self, revision_id: str, expected_cas_hash: str, 
                      expected_cgs_hash: str | None = None) -> bool:
        """Verify revision hashes match expected."""
        return check_revision_hashes(self.db, revision_id, expected_cas_hash, expected_cgs_hash)


# =============================================================================
# CAS Entity Repository
# =============================================================================

class CASEntityRepository(BaseRepository):
    """Repository for CAS entities."""
    
    def save_all(self, revision_id: str, cas: CAS, cas_hash: str) -> None:
        """Save all CAS entities for a revision."""
        now = self._now_iso()
        entities = []
        
        # Collect all entities
        for entity in cas.buildings:
            entities.append((entity.id, revision_id, EntityType.BUILDING.value, entity))
        for entity in cas.floors:
            entities.append((entity.id, revision_id, EntityType.FLOOR.value, entity))
        for entity in cas.rooms:
            entities.append((entity.id, revision_id, EntityType.ROOM.value, entity))
        for entity in cas.spaces:
            entities.append((entity.id, revision_id, EntityType.SPACE.value, entity))
        for entity in cas.walls:
            entities.append((entity.id, revision_id, EntityType.WALL.value, entity))
        for entity in cas.openings:
            entities.append((entity.id, revision_id, EntityType.OPENING.value, entity))
        for entity in cas.relationships:
            entities.append((entity.id, revision_id, EntityType.RELATIONSHIP.value, entity))
        for entity in cas.constraints:
            entities.append((entity.id, revision_id, EntityType.CONSTRAINT.value, entity))
        for entity in cas.requirements:
            entities.append((entity.id, revision_id, "requirement", entity))
        
        with self.db.transaction() as conn:
            # Delete existing
            conn.execute("DELETE FROM cas_entities WHERE revision_id = ?", (revision_id,))
            
            # Insert all
            for entity_id, rev_id, entity_type, entity in entities:
                conn.execute(
                    """INSERT INTO cas_entities (id, revision_id, entity_type, entity_json, cas_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity_id, rev_id, entity_type, 
                     entity.model_dump_json(mode="json", by_alias=True),
                     cas_hash, now)
                )
    
    def load_cas(self, revision_id: str) -> CAS | None:
        """Load complete CAS for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT entity_type, entity_json FROM cas_entities WHERE revision_id = ?",
                (revision_id,)
            )
            rows = cursor.fetchall()
            
            if not rows:
                return None
            
            # Reconstruct CAS
            project = None
            buildings, floors, rooms, spaces = [], [], [], []
            walls, openings, relationships, constraints, requirements = [], [], [], [], []
            
            for row in rows:
                entity_data = json.loads(row["entity_json"])
                entity_type = row["entity_type"]
                
                if entity_type == EntityType.PROJECT.value:
                    project = ProjectEntity.model_validate(entity_data)
                elif entity_type == EntityType.BUILDING.value:
                    buildings.append(BuildingEntity.model_validate(entity_data))
                elif entity_type == EntityType.FLOOR.value:
                    floors.append(FloorEntity.model_validate(entity_data))
                elif entity_type == EntityType.ROOM.value:
                    rooms.append(RoomEntity.model_validate(entity_data))
                elif entity_type == EntityType.SPACE.value:
                    spaces.append(SpaceEntity.model_validate(entity_data))
                elif entity_type == EntityType.WALL.value:
                    walls.append(WallEntity.model_validate(entity_data))
                elif entity_type == EntityType.OPENING.value:
                    openings.append(OpeningEntity.model_validate(entity_data))
                elif entity_type == EntityType.RELATIONSHIP.value:
                    relationships.append(RelationshipEntity.model_validate(entity_data))
                elif entity_type == EntityType.CONSTRAINT.value:
                    constraints.append(ConstraintEntity.model_validate(entity_data))
                elif entity_type == "requirement":
                    requirements.append(RequirementEntity.model_validate(entity_data))
            
            if project is None:
                return None
            
            # Get revision info for hashes
            rev_cursor = conn.execute(
                "SELECT cas_hash, cgs_hash FROM revisions WHERE id = ?",
                (revision_id,)
            )
            rev_row = rev_cursor.fetchone()
            
            cas = CAS(
                project=project,
                buildings=buildings,
                floors=floors,
                rooms=rooms,
                spaces=spaces,
                walls=walls,
                openings=openings,
                relationships=relationships,
                constraints=constraints,
                requirements=requirements,
            )
            return cas
    
    def get_entity(self, revision_id: str, entity_id: str) -> dict | None:
        """Get single entity by ID."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT entity_json FROM cas_entities WHERE revision_id = ? AND id = ?",
                (revision_id, entity_id)
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return json.loads(row["entity_json"])


# =============================================================================
# CGS Entity Repository
# =============================================================================

class CGSEntityRepository(BaseRepository):
    """Repository for CGS entities."""
    
    def save_all(self, revision_id: str, cgs: CGS, cgs_hash: str) -> None:
        """Save all CGS entities for a revision."""
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            # Delete existing
            conn.execute("DELETE FROM cgs_entities WHERE revision_id = ?", (revision_id,))
            
            # Insert all entity types
            for entity in cgs.room_polygons:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.room_id, revision_id, "room_polygon",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.wall_solids:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.wall_id, revision_id, "wall_solid",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.wall_faces:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (f"{entity.wall_id}_{entity.side}", revision_id, "wall_face",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.junctions:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.junction_id, revision_id, "junction",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.opening_geometries:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.opening_id, revision_id, "opening_geometry",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.geometric_relationships:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.relationship_id, revision_id, "geometric_relationship",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )
            
            for entity in cgs.entity_mappings:
                conn.execute(
                    """INSERT INTO cgs_entities (id, revision_id, entity_type, entity_json, cgs_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (entity.cas_entity_id, revision_id, "entity_mapping",
                     entity.model_dump_json(mode="json", by_alias=True),
                     cgs_hash, now)
                )


# =============================================================================
# Requirements Repository
# =============================================================================

class RequirementsRepository(BaseRepository):
    """Repository for requirements."""
    
    def save_all(self, revision_id: str, requirements: list[RequirementEntity]) -> None:
        """Save all requirements for a revision."""
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM requirements WHERE revision_id = ?", (revision_id,))
            
            for req in requirements:
                conn.execute(
                    """INSERT INTO requirements (id, revision_id, requirement_type, classification, description,
                       parameters, source, confidence, parent_requirement_id, related_entity_ids,
                       validation_status, validation_notes, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (req.id, revision_id, req.requirement_type.value, req.classification.value,
                     req.description, json.dumps(req.parameters), req.source, req.confidence,
                     req.parent_requirement_id, json.dumps(req.related_entity_ids),
                     req.validation_status.value, req.validation_notes, now)
                )
    
    def get_all(self, revision_id: str) -> list[RequirementEntity]:
        """Get all requirements for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM requirements WHERE revision_id = ?",
                (revision_id,)
            )
            return [RequirementEntity(
                id=row["id"],
                entity_type="requirement",
                revision_id=row["revision_id"],
                requirement_type=row["requirement_type"],
                classification=row["classification"],
                description=row["description"],
                parameters=json.loads(row["parameters"]) if row["parameters"] else {},
                source=row["source"],
                confidence=row["confidence"],
                parent_requirement_id=row["parent_requirement_id"],
                related_entity_ids=json.loads(row["related_entity_ids"]) if row["related_entity_ids"] else [],
                validation_status=row["validation_status"],
                validation_notes=row["validation_notes"],
                created_at=row["created_at"],
            ) for row in cursor.fetchall()]


# =============================================================================
# Validation Repository
# =============================================================================

class ValidationRepository(BaseRepository):
    """Repository for validation results."""
    
    def save_all(self, revision_id: str, results: list) -> None:
        """Save validation results for a revision."""
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM validations WHERE revision_id = ?", (revision_id,))
            
            for result in results:
                conn.execute(
                    """INSERT INTO validations (id, revision_id, rule_id, rule_type, status, message,
                       evidence, severity, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (self._generate_id(), revision_id, result.rule_id, result.rule_type.value,
                     result.status.value, result.message,
                     json.dumps(result.evidence.__dict__) if result.evidence else None,
                     result.severity, now)
                )
    
    def get_all(self, revision_id: str) -> list[dict]:
        """Get all validation results for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM validations WHERE revision_id = ? ORDER BY severity DESC",
                (revision_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def get_summary(self, revision_id: str) -> dict[str, int]:
        """Get validation summary counts by status."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT status, COUNT(*) as count FROM validations WHERE revision_id = ? GROUP BY status",
                (revision_id,)
            )
            return {row["status"]: row["count"] for row in cursor.fetchall()}


# =============================================================================
# Approval Repository
# =============================================================================

class ApprovalRepository(BaseRepository):
    """Repository for approvals."""
    
    def create(self, revision_id: str, approved_by: str, cas_hash: str,
               cgs_hash: str | None = None, policy_id: str | None = None,
               waiver: dict | None = None) -> str:
        """Create approval record."""
        approval_id = self._generate_id()
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO approvals (id, revision_id, approved_by, approved_at, policy_id,
                   waiver, cas_hash, cgs_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (approval_id, revision_id, approved_by, now, policy_id,
                 json.dumps(waiver or {}), cas_hash, cgs_hash, now)
            )
        
        return approval_id
    
    def get_for_revision(self, revision_id: str) -> list[dict]:
        """Get all approvals for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM approvals WHERE revision_id = ? ORDER BY approved_at DESC",
                (revision_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def get_latest(self, revision_id: str) -> dict | None:
        """Get latest approval for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM approvals WHERE revision_id = ? ORDER BY approved_at DESC LIMIT 1",
                (revision_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def verify_approval(self, revision_id: str, cas_hash: str, cgs_hash: str | None = None) -> bool:
        """Verify latest approval matches current hashes."""
        approval = self.get_latest(revision_id)
        if not approval:
            return False
        if approval["cas_hash"] != cas_hash:
            return False
        if cgs_hash and approval["cgs_hash"] != cgs_hash:
            return False
        return True


# =============================================================================
# Artifact Repository
# =============================================================================

class ArtifactRepository(BaseRepository):
    """Repository for artifacts."""
    
    def create(self, revision_id: str, artifact_type: str, file_path: Path,
               sha256: str, size_bytes: int, manifest_id: str | None = None) -> str:
        """Register an artifact."""
        artifact_id = self._generate_id()
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO artifacts (id, revision_id, manifest_id, artifact_type, file_path,
                   sha256, size_bytes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (artifact_id, revision_id, manifest_id, artifact_type,
                 str(file_path), sha256, size_bytes, now)
            )
        
        return artifact_id
    
    def get_for_revision(self, revision_id: str) -> list[dict]:
        """Get all artifacts for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM artifacts WHERE revision_id = ? ORDER BY created_at",
                (revision_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def get_for_manifest(self, manifest_id: str) -> list[dict]:
        """Get all artifacts for a manifest."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM artifacts WHERE manifest_id = ?",
                (manifest_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def verify_all(self, revision_id: str) -> tuple[bool, list[str]]:
        """Verify all artifacts for a revision exist and hashes match."""
        errors = []
        artifacts = self.get_for_revision(revision_id)
        
        for artifact in artifacts:
            path = Path(artifact["file_path"])
            if not path.exists():
                errors.append(f"Missing artifact file: {path}")
                continue
            
            # Verify hash
            import hashlib
            hasher = hashlib.sha256()
            with path.open("rb") as f:
                while chunk := f.read(8192):
                    hasher.update(chunk)
            if hasher.hexdigest() != artifact["sha256"]:
                errors.append(f"Hash mismatch for artifact: {path}")
        
        return len(errors) == 0, errors


# =============================================================================
# Manifest Repository
# =============================================================================

class ManifestRepository(BaseRepository):
    """Repository for publication manifests."""
    
    def create(self, revision_id: str, manifest: dict, sha256: str) -> str:
        """Create a new manifest."""
        manifest_id = self._generate_id()
        now = self._now_iso()
        
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO manifests (id, revision_id, manifest_json, sha256, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (manifest_id, revision_id, json.dumps(manifest), sha256, "pending", now)
            )
        
        return manifest_id
    
    def commit(self, manifest_id: str) -> bool:
        """Mark manifest as committed."""
        now = self._now_iso()
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE manifests SET status = ?, committed_at = ? WHERE id = ? AND status = 'pending'",
                ("committed", now, manifest_id)
            )
            return cursor.rowcount > 0
    
    def get(self, manifest_id: str) -> dict | None:
        """Get manifest by ID."""
        with self.db.read_only() as conn:
            cursor = conn.execute("SELECT * FROM manifests WHERE id = ?", (manifest_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            data = dict(row)
            data["manifest_json"] = json.loads(data["manifest_json"])
            return data
    
    def get_for_revision(self, revision_id: str) -> list[dict]:
        """Get all manifests for a revision."""
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM manifests WHERE revision_id = ? ORDER BY created_at DESC",
                (revision_id,)
            )
            results = []
            for row in cursor.fetchall():
                data = dict(row)
                data["manifest_json"] = json.loads(data["manifest_json"])
                results.append(data)
            return results
    
    def find_pending(self, older_than_hours: int = 24) -> list[dict]:
        """Find pending manifests older than threshold (for recovery)."""
        from datetime import timedelta
        cutoff = datetime.utcnow() - timedelta(hours=older_than_hours)
        cutoff_iso = cutoff.isoformat() + "Z"
        
        with self.db.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM manifests WHERE status = 'pending' AND created_at < ?",
                (cutoff_iso,)
            )
            results = []
            for row in cursor.fetchall():
                data = dict(row)
                data["manifest_json"] = json.loads(data["manifest_json"])
                results.append(data)
            return results