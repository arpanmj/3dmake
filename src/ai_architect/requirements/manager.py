"""Requirements management - CRUD, validation, and lifecycle."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from ..core.entities import RequirementEntity, RequirementClassification, ValidationStatus
from ..core.cas import CASManager
from ..persistence.repository import RequirementsRepository
from .models import RequirementSet, RequirementFactory


class RequirementsManager:
    """Manages requirements lifecycle for a project."""
    
    def __init__(self, cas_manager: CASManager, repo: RequirementsRepository):
        self.cas_manager = cas_manager
        self.repo = repo
        self._requirement_set: RequirementSet | None = None
    
    def load_from_revision(self, revision_id: str) -> RequirementSet:
        """Load requirements from a revision."""
        entities = self.repo.get_all(revision_id)
        self._requirement_set = RequirementSet.from_entities(entities)
        return self._requirement_set
    
    def get_current_set(self) -> RequirementSet | None:
        """Get current requirement set."""
        return self._requirement_set
    
    def set_requirements(self, req_set: RequirementSet, project_id: str) -> list[RequirementEntity]:
        """Set complete requirement set for a project."""
        self._requirement_set = req_set
        return req_set.to_entities(project_id)
    
    def add_requirement(self, entity: RequirementEntity) -> None:
        """Add a single requirement to current set."""
        if self._requirement_set is None:
            self._requirement_set = RequirementSet()
        
        # Add to appropriate list based on type
        params = entity.parameters
        if entity.requirement_type.value == "plot":
            self._requirement_set.plot = params
        elif entity.requirement_type.value == "building":
            self._requirement_set.building = params
        elif entity.requirement_type.value == "floor":
            self._requirement_set.floors.append(params)
        elif entity.requirement_type.value == "room":
            self._requirement_set.rooms.append(params)
        elif entity.requirement_type.value == "dimension":
            self._requirement_set.dimensions.append(params)
        elif entity.requirement_type.value == "orientation":
            self._requirement_set.orientations.append(params)
        elif entity.requirement_type.value == "access":
            self._requirement_set.access.append(params)
        elif entity.requirement_type.value == "circulation":
            self._requirement_set.circulation.append(params)
        elif entity.requirement_type.value == "budget":
            self._requirement_set.budget = params
        elif entity.requirement_type.value == "style":
            self._requirement_set.style = params
        elif entity.requirement_type.value == "jurisdiction":
            self._requirement_set.jurisdiction = params
    
    def remove_requirement(self, requirement_id: str) -> bool:
        """Remove requirement by ID from current set."""
        if self._requirement_set is None:
            return False
        
        # Check each list
        for attr_name in ["floors", "rooms", "dimensions", "orientations", "access", "circulation"]:
            items = getattr(self._requirement_set, attr_name)
            for i, item in enumerate(items):
                if hasattr(item, 'id') and item.id == requirement_id:
                    items.pop(i)
                    return True
        
        # Check single items
        for attr_name in ["plot", "building", "budget", "style", "jurisdiction"]:
            item = getattr(self._requirement_set, attr_name)
            if item and hasattr(item, 'id') and item.id == requirement_id:
                setattr(self._requirement_set, attr_name, None)
                return True
        
        return False
    
    def update_classification(self, requirement_id: str, 
                              classification: RequirementClassification) -> bool:
        """Update requirement classification."""
        if self._requirement_set is None:
            return False
        
        # Would need to track entities with IDs - simplified for now
        return False
    
    def validate_requirements(self, cas: Any = None) -> tuple[bool, list[str]]:
        """Validate requirement set for consistency and completeness.
        
        Returns (is_valid, errors).
        """
        if self._requirement_set is None:
            return False, ["No requirements loaded"]
        
        errors = []
        warnings = []
        
        # Check plot requirements
        if self._requirement_set.plot is None:
            errors.append("Missing plot requirements")
        
        # Check building requirements
        if self._requirement_set.building is None:
            errors.append("Missing building requirements")
        
        # Check at least one floor
        if not self._requirement_set.floors:
            errors.append("At least one floor required")
        
        # Check rooms
        if not self._requirement_set.rooms:
            warnings.append("No room requirements defined")
        
        # Check for conflicting requirements
        for room in self._requirement_set.rooms:
            if room.min_area_mm2 and room.max_area_mm2:
                if room.min_area_mm2 > room.max_area_mm2:
                    errors.append(f"Room {room.room_type}: min_area > max_area")
            
            if room.min_width_mm and room.min_height_mm:
                min_area = room.min_width_mm * room.min_height_mm
                if room.min_area_mm2 and min_area > room.min_area_mm2:
                    warnings.append(f"Room {room.room_type}: min dimensions imply area > min_area")
        
        # Check jurisdiction
        if self._requirement_set.jurisdiction is None:
            warnings.append("No jurisdiction specified - regulatory validation limited")
        
        return len(errors) == 0, errors + warnings
    
    def get_capability_report(self) -> dict[str, Any]:
        """Generate capability report showing what can/cannot be supported."""
        if self._requirement_set is None:
            return {"supported": [], "unsupported": ["No requirements loaded"]}
        
        supported = []
        unsupported = []
        
        # Check each requirement type
        if self._requirement_set.plot:
            supported.append("plot")
        else:
            unsupported.append("plot")
        
        if self._requirement_set.building:
            supported.append("building")
        else:
            unsupported.append("building")
        
        if self._requirement_set.floors:
            supported.append("floors")
            if len(self._requirement_set.floors) > 1:
                unsupported.append("multi_floor (only single-floor supported initially)")
        else:
            unsupported.append("floors")
        
        if self._requirement_set.rooms:
            supported.append("rooms")
            for room in self._requirement_set.rooms:
                if room.required_orientation and room.required_orientation not in [0, 90]:
                    unsupported.append(f"room_orientation_{room.room_type} (only 0°/90° supported)")
        else:
            unsupported.append("rooms")
        
        if self._requirement_set.dimensions:
            supported.append("dimensions")
        
        if self._requirement_set.orientations:
            supported.append("orientations")
        
        if self._requirement_set.access:
            supported.append("access")
        
        if self._requirement_set.circulation:
            supported.append("circulation")
        
        if self._requirement_set.budget:
            supported.append("budget")
        
        if self._requirement_set.style:
            supported.append("style")
        
        if self._requirement_set.jurisdiction:
            supported.append("jurisdiction")
            # Check if Nepal-specific
            if "NP" in self._requirement_set.jurisdiction.jurisdiction_code:
                supported.append("nepal_regulations")
        
        # Check for unsupported features
        unsupported_features = [
            "curved_walls",
            "non_orthogonal_rooms",
            "multi_floor",
            "complex_roofs",
            "structural_analysis",
            "mechanical_systems",
            "detailed_furniture",
        ]
        unsupported.extend(unsupported_features)
        
        return {
            "supported": supported,
            "unsupported": unsupported,
            "room_count": len(self._requirement_set.rooms),
            "floor_count": len(self._requirement_set.floors),
        }
    
    def save_to_revision(self, revision_id: str) -> None:
        """Save current requirements to revision."""
        if self._requirement_set is None:
            return
        
        entities = self._requirement_set.to_entities(revision_id)
        self.repo.save_all(revision_id, entities)
    
    def clone_for_revision(self, source_revision_id: str, target_revision_id: str) -> None:
        """Clone requirements from one revision to another."""
        entities = self.repo.get_all(source_revision_id)
        for entity in entities:
            entity.revision_id = target_revision_id
            entity.id = str(uuid4())  # New ID for new revision
        self.repo.save_all(target_revision_id, entities)