"""CAS-CAD synchronization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from enum import Enum
from uuid import uuid4

from ..core.entities import CAS
from ..core.cgs import CGS
from .models import FCObject, create_fc_objects_from_cas
from .adapter import FreeCADAdapter


class SyncDirection(str, Enum):
    """Sync direction."""
    CAS_TO_CAD = "cas_to_cad"
    CAD_TO_CAS = "cad_to_cas"


class SyncStatus(str, Enum):
    """Sync operation status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CONFLICT = "conflict"


@dataclass
class SyncConflict:
    """Synchronization conflict."""
    conflict_id: str = field(default_factory=lambda: str(uuid4()))
    entity_id: str = ""
    entity_type: str = ""
    cas_value: Any = None
    cad_value: Any = None
    description: str = ""
    resolution: str | None = None  # "cas_wins", "cad_wins", "merge", "manual"


@dataclass
class SyncProposal:
    """Proposed synchronization changes."""
    proposal_id: str = field(default_factory=lambda: str(uuid4()))
    direction: SyncDirection = SyncDirection.CAS_TO_CAD
    cas_revision_id: str = ""
    cad_document: str = ""
    conflicts: list[SyncConflict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    status: SyncStatus = SyncStatus.PENDING
    created_at: str = ""


@dataclass
class SyncResult:
    """Result of synchronization."""
    success: bool = False
    proposal: SyncProposal | None = None
    applied_changes: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class CASCADSync:
    """Manages CAS-CAD synchronization."""
    
    def __init__(self, adapter: FreeCADAdapter):
        self.adapter = adapter
        self._pending_proposals: dict[str, SyncProposal] = {}
    
    def sync_cas_to_cad(self, cas: CAS, cad_document: str) -> SyncResult:
        """Push CAS changes to CAD."""
        # Create FC objects from CAS
        fc_objects = create_fc_objects_from_cas(cas)
        
        # Send to FreeCAD
        proposal = SyncProposal(
            direction=SyncDirection.CAS_TO_CAD,
            cas_revision_id=getattr(cas, 'revision_id', ''),
            cad_document=cad_document,
        )
        
        # For now, use the adapter's create_building method
        success = self.adapter.create_building(cas)
        
        if success:
            proposal.status = SyncStatus.COMPLETED
            return SyncResult(success=True, proposal=proposal)
        else:
            proposal.status = SyncStatus.FAILED
            return SyncResult(success=False, proposal=proposal, errors=["Failed to create building in FreeCAD"])
    
    def detect_conflicts(self, cas: CAS, cad_data: dict) -> list[SyncConflict]:
        """Detect conflicts between CAS and CAD."""
        conflicts = []
        
        # Compare room positions
        fc_objects = create_fc_objects_from_cas(cas)
        
        for cas_room in cas.rooms:
            fc_room = next((o for o in fc_objects.values() 
                          if o.object_type.value == "room" and 
                          o.properties.get("room_type") == cas_room.room_type), None)
            
            if fc_room:
                cad_x = fc_room.placement.get("x", 0)
                cad_y = fc_room.placement.get("y", 0)
                
                if cas_room.geometry.x != cad_x or cas_room.geometry.y != cad_y:
                    conflicts.append(SyncConflict(
                        entity_id=cas_room.id,
                        entity_type="room",
                        cas_value={"x": cas_room.geometry.x, "y": cas_room.geometry.y},
                        cad_value={"x": cad_x, "y": cad_y},
                        description=f"Room {cas_room.id} position mismatch",
                    ))
        
        return conflicts
    
    def create_sync_proposal(self, cas: CAS, cad_document: str,
                            direction: SyncDirection = SyncDirection.CAS_TO_CAD) -> SyncProposal:
        """Create synchronization proposal for user review."""
        if direction == SyncDirection.CAS_TO_CAD:
            conflicts = self.detect_conflicts(cas, {})
            proposal = SyncProposal(
                direction=direction,
                cas_revision_id=getattr(cas, 'revision_id', ''),
                cad_document=cad_document,
                conflicts=conflicts,
            )
        else:
            # CAD to CAS - would need to read from FreeCAD
            proposal = SyncProposal(
                direction=direction,
                cas_revision_id=getattr(cas, 'revision_id', ''),
                cad_document=cad_document,
            )
        
        self._pending_proposals[proposal.proposal_id] = proposal
        return proposal
    
    def apply_proposal(self, proposal_id: str, resolutions: dict[str, str]) -> SyncResult:
        """Apply sync proposal with conflict resolutions."""
        proposal = self._pending_proposals.get(proposal_id)
        if not proposal:
            return SyncResult(success=False, errors=["Proposal not found"])
        
        # Apply resolutions
        for conflict in proposal.conflicts:
            resolution = resolutions.get(conflict.conflict_id)
            if resolution:
                conflict.resolution = resolution
        
        # Execute sync
        if proposal.direction == SyncDirection.CAS_TO_CAD:
            result = self.sync_cas_to_cad(
                CAS(),  # Would need actual CAS
                proposal.cad_document,
            )
        else:
            result = SyncResult(success=False, errors=["CAD to CAS not implemented"])
        
        if result.success:
            proposal.status = SyncStatus.COMPLETED
        else:
            proposal.status = SyncStatus.FAILED
        
        return result
    
    def get_pending_proposals(self) -> list[SyncProposal]:
        return list(self._pending_proposals.values())


def create_sync_manager(adapter: FreeCADAdapter) -> CASCADSync:
    return CASCADSync(adapter)