"""Edit mode definitions and behavior."""

from __future__ import annotations

from enum import Enum
from dataclasses import dataclass, field
from typing import Any

from ..core.entities import CAS
from ..config.constants import EditMode


class PinType(str, Enum):
    """Types of pinned geometry."""
    USER_PINNED = "user_pinned"       # Explicitly pinned by user
    CONSTRAINT_PINNED = "constraint_pinned"  # Pinned by hard constraint
    APPROVAL_PINNED = "approval_pinned"      # Pinned by approved revision


@dataclass
class Pin:
    """Geometry pin."""
    entity_id: str
    entity_type: str
    pin_type: PinType
    reason: str = ""
    created_at: str = ""


class EditModeBehavior:
    """Defines behavior for each edit mode."""
    
    @staticmethod
    def can_modify_entity(cas: CAS, entity_id: str, entity_type: str, 
                          mode: EditMode, pins: list[Pin]) -> tuple[bool, str]:
        """Check if entity can be modified in given mode."""
        # Check mode first - some modes prohibit all modifications
        if mode == EditMode.VALIDATE_ONLY:
            return False, "Validate only mode"
        
        # Check pins
        for pin in pins:
            if pin.entity_id == entity_id:
                if mode == EditMode.PINNED_EDIT:
                    return False, f"Entity pinned: {pin.reason}"
                elif mode == EditMode.SUGGESTED_EDIT:
                    return True, "Pinned but suggested edit allowed"
                elif mode == EditMode.REDESIGN:
                    return True, "Redesign mode ignores pins"
        
        # Check revision status
        # (Would need access to revision status)
        
        return True, ""
    
    @staticmethod
    def get_allowed_operations(mode: EditMode) -> list[str]:
        """Get list of allowed operations for mode."""
        if mode == EditMode.PINNED_EDIT:
            return ["move_unpinned", "resize_unpinned", "modify_unpinned"]
        elif mode == EditMode.SUGGESTED_EDIT:
            return ["move", "resize", "modify", "suggest_pins"]
        elif mode == EditMode.VALIDATE_ONLY:
            return ["validate"]
        elif mode == EditMode.REDESIGN:
            return ["move", "resize", "modify", "rebuild", "clear_pins"]
        return []
    
    @staticmethod
    def requires_resolve(mode: EditMode) -> bool:
        """Check if mode requires constraint re-solving."""
        return mode in [EditMode.SUGGESTED_EDIT, EditMode.REDESIGN]
    
    @staticmethod
    def creates_draft_checkpoint(mode: EditMode) -> bool:
        """Check if mode creates draft checkpoint."""
        return mode in [EditMode.PINNED_EDIT, EditMode.SUGGESTED_EDIT, EditMode.REDESIGN]


@dataclass
class EditContext:
    """Context for editing operation."""
    cas: CAS
    mode: EditMode
    pins: list[Pin] = field(default_factory=list)
    revision_id: str = ""
    user_id: str = ""
    
    def can_edit(self, entity_id: str, entity_type: str) -> tuple[bool, str]:
        """Check if entity can be edited."""
        return EditModeBehavior.can_modify_entity(
            self.cas, entity_id, entity_type, self.mode, self.pins
        )
    
    def get_allowed_operations(self) -> list[str]:
        return EditModeBehavior.get_allowed_operations(self.mode)
    
    def needs_resolve(self) -> bool:
        return EditModeBehavior.requires_resolve(self.mode)
    
    def creates_checkpoint(self) -> bool:
        return EditModeBehavior.creates_draft_checkpoint(self.mode)