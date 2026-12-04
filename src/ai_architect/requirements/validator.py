"""Requirements validation against CAS/CGS and capabilities."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass

from ..core import CAS, CGS
from ..core.entities import RequirementEntity, RequirementClassification, ValidationStatus
from .manager import RequirementsManager
from .models import RequirementSet


@dataclass
class ValidationIssue:
    """Single validation issue."""
    requirement_id: str
    severity: str  # error, warning, info
    message: str
    suggestion: str | None = None


class RequirementsValidator:
    """Validates requirements against project state and capabilities."""
    
    def __init__(self, manager: RequirementsManager):
        self.manager = manager
    
    def validate_against_cas(self, cas: CAS, req_set: RequirementSet | None = None) -> list[ValidationIssue]:
        """Validate requirements against CAS entities."""
        issues = []
        req_set = req_set or self.manager.get_current_set()
        
        if req_set is None:
            return [ValidationIssue("", "error", "No requirements to validate")]
        
        # Check plot requirements against building footprint
        if req_set.plot and cas.buildings:
            building = cas.buildings[0]
            footprint_area = building.footprint.width * building.footprint.height * 0.25  # mm²
            
            if req_set.plot.min_area_mm2 and footprint_area < req_set.plot.min_area_mm2:
                issues.append(ValidationIssue(
                    "", "error",
                    f"Building footprint area ({footprint_area:.0f}mm²) < min plot area ({req_set.plot.min_area_mm2:.0f}mm²)",
                    "Increase building footprint or adjust plot requirements"
                ))
            
            if req_set.plot.max_area_mm2 and footprint_area > req_set.plot.max_area_mm2:
                issues.append(ValidationIssue(
                    "", "warning",
                    f"Building footprint area ({footprint_area:.0f}mm²) > max plot area ({req_set.plot.max_area_mm2:.0f}mm²)",
                    "Reduce building footprint or adjust plot requirements"
                ))
        
        # Check room requirements against CAS rooms
        for room_req in req_set.rooms:
            matching_rooms = [r for r in cas.rooms if r.room_type == room_req.room_type]
            if not matching_rooms:
                issues.append(ValidationIssue(
                    "", "warning",
                    f"No rooms of type '{room_req.room_type}' found in CAS",
                    f"Add a {room_req.room_type} room or remove requirement"
                ))
            else:
                for room in matching_rooms:
                    area_mm2 = room.geometry.width * room.geometry.height * 0.25
                    width_mm = room.geometry.width * 0.5
                    height_mm = room.geometry.height * 0.5
                    
                    if room_req.min_area_mm2 and area_mm2 < room_req.min_area_mm2:
                        issues.append(ValidationIssue(
                            room.id, "error",
                            f"Room {room.id} area ({area_mm2:.0f}mm²) < min required ({room_req.min_area_mm2:.0f}mm²)"
                        ))
                    
                    if room_req.max_area_mm2 and area_mm2 > room_req.max_area_mm2:
                        issues.append(ValidationIssue(
                            room.id, "warning",
                            f"Room {room.id} area ({area_mm2:.0f}mm²) > max required ({room_req.max_area_mm2:.0f}mm²)"
                        ))
                    
                    if room_req.min_width_mm and width_mm < room_req.min_width_mm:
                        issues.append(ValidationIssue(
                            room.id, "error",
                            f"Room {room.id} width ({width_mm:.0f}mm) < min required ({room_req.min_width_mm:.0f}mm)"
                        ))
                    
                    if room_req.min_height_mm and height_mm < room_req.min_height_mm:
                        issues.append(ValidationIssue(
                            room.id, "error",
                            f"Room {room.id} height ({height_mm:.0f}mm) < min required ({room_req.min_height_mm:.0f}mm)"
                        ))
                    
                    # Check orientation
                    if room_req.required_orientation is not None:
                        if room.geometry.orientation != room_req.required_orientation:
                            issues.append(ValidationIssue(
                                room.id, "warning",
                                f"Room {room.id} orientation ({room.geometry.orientation}°) != required ({room_req.required_orientation}°)"
                            ))
        
        # Check access requirements
        for access_req in req_set.access:
            # Simplified check - would need door/window data
            pass
        
        # Check circulation requirements
        for circ_req in req_set.circulation:
            # Would need space/corridor data
            pass
        
        return issues
    
    def validate_against_cgs(self, cgs: CGS, req_set: RequirementSet | None = None) -> list[ValidationIssue]:
        """Validate requirements against CGS geometry."""
        issues = []
        req_set = req_set or self.manager.get_current_set()
        
        if req_set is None:
            return [ValidationIssue("", "error", "No requirements to validate")]
        
        # Check room areas from CGS polygons
        for room_poly in cgs.room_polygons:
            room_req = next((r for r in req_set.rooms if r.room_type == "generic"), None)
            if room_req and room_req.min_area_mm2:
                if room_poly.area_mm2 < room_req.min_area_mm2:
                    issues.append(ValidationIssue(
                        room_poly.room_id, "error",
                        f"Room {room_poly.room_id} CGS area ({room_poly.area_mm2:.0f}mm²) < min required ({room_req.min_area_mm2:.0f}mm²)"
                    ))
        
        # Check wall thicknesses
        for wall_solid in cgs.wall_solids:
            if wall_solid.thickness_mm < 50:
                issues.append(ValidationIssue(
                    wall_solid.wall_id, "warning",
                    f"Wall {wall_solid.wall_id} thickness ({wall_solid.thickness_mm}mm) very thin"
                ))
        
        return issues
    
    def validate_capabilities(self, req_set: RequirementSet | None = None) -> list[ValidationIssue]:
        """Validate requirements against system capabilities."""
        issues = []
        req_set = req_set or self.manager.get_current_set()
        
        if req_set is None:
            return [ValidationIssue("", "error", "No requirements to validate")]
        
        # Check for unsupported features
        if req_set.floors and len(req_set.floors) > 1:
            issues.append(ValidationIssue(
                "", "error",
                "Multi-floor buildings not supported in initial release",
                "Limit to single floor or use future release"
            ))
        
        for room in req_set.rooms:
            if room.required_orientation and room.required_orientation not in [0, 90, 180, 270]:
                issues.append(ValidationIssue(
                    "", "error",
                    f"Room {room.room_type} requires orientation {room.required_orientation}° (only 0°/90° supported)"
                ))
        
        return issues
    
    def validate_all(self, cas: CAS, cgs: CGS | None = None, 
                     req_set: RequirementSet | None = None) -> list[ValidationIssue]:
        """Run all validations."""
        all_issues = []
        all_issues.extend(self.validate_capabilities(req_set))
        all_issues.extend(self.validate_against_cas(cas, req_set))
        if cgs:
            all_issues.extend(self.validate_against_cgs(cgs, req_set))
        return all_issues
    
    def get_validation_summary(self, issues: list[ValidationIssue]) -> dict[str, int]:
        """Get summary counts by severity."""
        summary = {"error": 0, "warning": 0, "info": 0}
        for issue in issues:
            summary[issue.severity] = summary.get(issue.severity, 0) + 1
        return summary
    
    def has_blocking_issues(self, issues: list[ValidationIssue]) -> bool:
        """Check if any blocking (error) issues exist."""
        return any(issue.severity == "error" for issue in issues)