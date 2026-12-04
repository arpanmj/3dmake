"""FCStd verification by reopening."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from pathlib import Path

from ..core.entities import CAS, CGS
from ..core.hashing import hash_cas, hash_cgs
from .adapter import FreeCADAdapter


@dataclass
class VerificationResult:
    """Result of FCStd verification."""
    valid: bool = False
    file_path: str = ""
    file_hash: str = ""
    cas_hash_match: bool = False
    cgs_hash_match: bool = False
    geometry_errors: list[str] = field(default_factory=list)
    dimension_errors: list[str] = field(default_factory=list)
    relationship_errors: list[str] = field(default_factory=list)
    mapping_errors: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def verify_fcstd_file(filepath: Path, expected_cas_hash: str, 
                      expected_cgs_hash: str | None = None) -> VerificationResult:
    """Verify FCStd file by reopening in FreeCAD."""
    result = VerificationResult(
        file_path=str(filepath),
    )
    
    if not filepath.exists():
        result.geometry_errors.append(f"File not found: {filepath}")
        return result
    
    # Compute file hash
    import hashlib
    hasher = hashlib.sha256()
    with filepath.open("rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    result.file_hash = hasher.hexdigest()
    
    # Use FreeCAD adapter to verify
    try:
        with FreeCADAdapter() as adapter:
            # Open document
            if not adapter.process.send_command("open_document", {"filepath": str(filepath)}).success:
                result.geometry_errors.append("Failed to open FCStd file")
                return result
            
            # Get geometry from FreeCAD
            verify_response = adapter.process.send_command("verify_geometry", {
                "expected_cas_hash": expected_cas_hash,
                "expected_cgs_hash": expected_cgs_hash,
            })
            
            if verify_response.success:
                data = verify_response.result
                result.valid = data.get("valid", False)
                result.cas_hash_match = data.get("cas_hash_match", False)
                result.cgs_hash_match = data.get("cgs_hash_match", False)
                result.geometry_errors = data.get("geometry_errors", [])
                result.dimension_errors = data.get("dimension_errors", [])
                result.relationship_errors = data.get("relationship_errors", [])
                result.mapping_errors = data.get("mapping_errors", [])
                result.details = data.get("details", {})
            else:
                result.geometry_errors.append(f"Verification failed: {verify_response.error}")
    
    except Exception as e:
        result.geometry_errors.append(f"Verification exception: {e}")
    
    return result


def verify_cas_in_freecad(adapter: FreeCADAdapter, cas: CAS) -> tuple[bool, list[str]]:
    """Verify CAS geometry matches FreeCAD document."""
    # Get all object IDs from CAS mapping
    # This would use the CAS-CAD mapping
    errors = []
    
    # Request verification from FreeCAD
    response = adapter.process.send_command("verify_cas", {
        "cas_data": cas.model_dump(mode="json") if hasattr(cas, 'model_dump') else {},
    })
    
    if response.success:
        return response.result.get("valid", False), response.result.get("errors", [])
    else:
        return False, [response.error or "Verification request failed"]


def extract_geometry_from_freecad(adapter: FreeCADAdapter) -> dict[str, Any]:
    """Extract geometry data from FreeCAD document."""
    response = adapter.process.send_command("extract_geometry", {})
    if response.success:
        return response.result
    return {}


def compare_geometry(cas_geometry: dict, fc_geometry: dict) -> tuple[bool, list[str]]:
    """Compare CAS and FreeCAD geometry."""
    errors = []
    
    # Compare room positions
    cas_rooms = cas_geometry.get("rooms", {})
    fc_rooms = fc_geometry.get("rooms", {})
    
    for room_id, cas_room in cas_rooms.items():
        fc_room = fc_rooms.get(room_id)
        if not fc_room:
            errors.append(f"Room {room_id} missing in FreeCAD")
            continue
        
        # Compare position (with tolerance)
        tolerance = 1  # 0.5mm units
        if abs(cas_room.get("x", 0) - fc_room.get("x", 0)) > tolerance:
            errors.append(f"Room {room_id} X mismatch: CAS={cas_room['x']}, FC={fc_room['x']}")
        if abs(cas_room.get("y", 0) - fc_room.get("y", 0)) > tolerance:
            errors.append(f"Room {room_id} Y mismatch: CAS={cas_room['y']}, FC={fc_room['y']}")
        if cas_room.get("width") != fc_room.get("width"):
            errors.append(f"Room {room_id} width mismatch")
        if cas_room.get("height") != fc_room.get("height"):
            errors.append(f"Room {room_id} height mismatch")
    
    return len(errors) == 0, errors


def full_verification_pipeline(filepath: Path, cas: CAS, cgs: CGS | None = None) -> VerificationResult:
    """Run complete verification pipeline."""
    cas_hash = hash_cas(cas)
    cgs_hash = hash_cgs(cgs) if cgs else None
    
    result = verify_fcstd_file(filepath, cas_hash, cgs_hash)
    
    # Additional checks
    if result.valid:
        # Verify CAS-CAD mapping
        mapping_valid, mapping_errors = verify_cas_cad_mapping(filepath, cas)
        result.mapping_errors.extend(mapping_errors)
        if not mapping_valid:
            result.valid = False
    
    return result


def verify_cas_cad_mapping(filepath: Path, cas: CAS) -> tuple[bool, list[str]]:
    """Verify CAS to CAD entity mapping."""
    errors = []
    
    try:
        with FreeCADAdapter() as adapter:
            if not adapter.process.send_command("open_document", {"filepath": str(filepath)}).success:
                return False, ["Failed to open document"]
            
            response = adapter.process.send_command("verify_mapping", {
                "cas_entities": [e.id for e in cas.rooms + cas.walls + cas.openings],
            })
            
            if response.success:
                return response.result.get("valid", False), response.result.get("errors", [])
            else:
                return False, [response.error or "Mapping verification failed"]
    except Exception as e:
        return False, [f"Mapping verification error: {e}"]