"""CAS (Canonical Architectural Specification) management."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field

from .entities import CAS as CASEntity, ProjectEntity, generate_id, now_iso
from .hashing import hash_cas, compute_generator_fingerprint
from .serialization import model_to_canonical_json, write_canonical_json, read_canonical_json
from ..config.constants import EntityType


class CASManager:
    """Manages CAS lifecycle: creation, validation, serialization, hashing."""
    
    def __init__(self, generator_version: str = "1.0.0"):
        self.generator_version = generator_version
        self.generator_fingerprint = compute_generator_fingerprint("cas", generator_version)
    
    def create_new_project(self, name: str, description: str = "") -> CASEntity:
        """Create a new CAS with a project entity."""
        project = ProjectEntity(
            id=generate_id(),
            entity_type=EntityType.PROJECT,
            revision_id="",  # Will be set when revision is created
            name=name,
            description=description,
        )
        
        cas = CASEntity(
            project=project,
            cas_version=1,
            generator_fingerprint=self.generator_fingerprint,
        )
        
        # Update project revision_id to match a placeholder
        project.revision_id = "draft"
        
        return cas
    
    def validate_cas(self, cas: CASEntity) -> tuple[bool, list[str]]:
        """Validate CAS internal consistency.
        
        Returns (is_valid, error_messages).
        """
        errors = []
        
        # Check project exists
        if cas.project is None:
            errors.append("Missing project entity")
        
        # Validate references
        ref_errors = cas.validate_references()
        errors.extend(ref_errors)
        
        # Check for duplicate IDs
        all_ids = set()
        for collection in [cas.buildings, cas.floors, cas.rooms, cas.spaces,
                           cas.walls, cas.openings, cas.relationships, cas.constraints, cas.requirements]:
            for entity in collection:
                if entity.id in all_ids:
                    errors.append(f"Duplicate entity ID: {entity.id}")
                all_ids.add(entity.id)
        
        if cas.project.id in all_ids:
            errors.append("Project ID duplicates entity ID")
        
        return len(errors) == 0, errors
    
    def compute_hash(self, cas: CASEntity) -> str:
        """Compute canonical hash of CAS."""
        return hash_cas(cas)
    
    def serialize(self, cas: CASEntity) -> str:
        """Serialize CAS to canonical JSON."""
        # Exclude metadata for canonical hash
        return model_to_canonical_json(cas, exclude={"generated_at", "generator_fingerprint", "cas_version"})
    
    def save(self, cas: CASEntity, filepath: str) -> None:
        """Save CAS to file."""
        write_canonical_json(filepath, cas)
    
    def load(self, filepath: str) -> CASEntity:
        """Load CAS from file."""
        data = read_canonical_json(filepath)
        return CASEntity.model_validate(data)
    
    def clone_for_revision(self, cas: CASEntity, new_revision_id: str) -> CASEntity:
        """Create a copy of CAS for a new revision."""
        import copy
        new_cas = copy.deepcopy(cas)
        new_cas.generated_at = now_iso()
        # Update all entity revision_ids
        for collection in [new_cas.buildings, new_cas.floors, new_cas.rooms, new_cas.spaces,
                           new_cas.walls, new_cas.openings, new_cas.relationships, 
                           new_cas.constraints, new_cas.requirements]:
            for entity in collection:
                entity.revision_id = new_revision_id
                entity.updated_at = now_iso()
        new_cas.project.revision_id = new_revision_id
        new_cas.project.updated_at = now_iso()
        return new_cas


# =============================================================================
# CAS Diff/Comparison
# =============================================================================

class CASDiff(BaseModel):
    """Difference between two CAS versions."""
    added: dict[str, list[str]] = Field(default_factory=dict)  # entity_type -> [ids]
    removed: dict[str, list[str]] = Field(default_factory=dict)
    modified: dict[str, list[str]] = Field(default_factory=dict)
    unchanged: dict[str, list[str]] = Field(default_factory=dict)


def diff_cas(old_cas: CASEntity, new_cas: CASEntity) -> CASDiff:
    """Compute diff between two CAS versions."""
    diff = CASDiff()
    
    entity_types = [
        ("buildings", EntityType.BUILDING),
        ("floors", EntityType.FLOOR),
        ("rooms", EntityType.ROOM),
        ("spaces", EntityType.SPACE),
        ("walls", EntityType.WALL),
        ("openings", EntityType.OPENING),
        ("relationships", EntityType.RELATIONSHIP),
        ("constraints", EntityType.CONSTRAINT),
        ("requirements", EntityType.RELATIONSHIP),  # requirements use relationship type
    ]
    
    for attr_name, entity_type in entity_types:
        old_entities = {e.id: e for e in getattr(old_cas, attr_name)}
        new_entities = {e.id: e for e in getattr(new_cas, attr_name)}
        
        old_ids = set(old_entities.keys())
        new_ids = set(new_entities.keys())
        
        diff.added[entity_type.value] = list(new_ids - old_ids)
        diff.removed[entity_type.value] = list(old_ids - new_ids)
        
        # Check modified (same ID, different content)
        for eid in old_ids & new_ids:
            old_data = old_entities[eid].model_dump(mode="json", exclude={"updated_at"})
            new_data = new_entities[eid].model_dump(mode="json", exclude={"updated_at"})
            if old_data != new_data:
                diff.modified.setdefault(entity_type.value, []).append(eid)
            else:
                diff.unchanged.setdefault(entity_type.value, []).append(eid)
    
    return diff