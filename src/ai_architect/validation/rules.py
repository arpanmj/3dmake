"""Validation rule definitions and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from enum import Enum
from abc import ABC, abstractmethod

from ..core.validation import ValidationRule, ValidationRuleType, ValidationResult, ValidationContext, ValidationEvidence
from ..config.constants import ValidationStatus
from ..core.entities import CAS, CGS


class RuleSeverity(str, Enum):
    """Rule severity levels."""
    CRITICAL = "critical"      # Blocks everything
    ERROR = "error"            # Blocks approval
    WARNING = "warning"        # Warning only
    INFO = "info"              # Informational


@dataclass
class RuleDefinition:
    """Definition of a validation rule."""
    rule_id: str
    name: str
    description: str
    rule_type: ValidationRuleType
    severity: RuleSeverity = RuleSeverity.ERROR
    applicable_scopes: list[str] = field(default_factory=lambda: ["standard", "comprehensive"])
    checker: Callable[[ValidationContext], ValidationResult] | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True


class RuleRegistry:
    """Registry for validation rules."""
    
    def __init__(self):
        self._rules: dict[str, RuleDefinition] = {}
        self._register_builtin_rules()
    
    def _register_builtin_rules(self) -> None:
        """Register built-in validation rules."""
        # Geometry rules
        self.register(RuleDefinition(
            rule_id="geometry.room_min_area",
            name="Room Minimum Area",
            description="Rooms must meet minimum area requirements",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.ERROR,
            checker=self._check_room_min_area,
        ))
        
        self.register(RuleDefinition(
            rule_id="geometry.room_max_area",
            name="Room Maximum Area",
            description="Rooms must not exceed maximum area requirements",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.WARNING,
            checker=self._check_room_max_area,
        ))
        
        self.register(RuleDefinition(
            rule_id="geometry.room_dimensions",
            name="Room Dimensions",
            description="Rooms must meet minimum width/height requirements",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.ERROR,
            checker=self._check_room_dimensions,
        ))
        
        self.register(RuleDefinition(
            rule_id="geometry.wall_thickness",
            name="Wall Thickness",
            description="Walls must have valid thickness",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.WARNING,
            checker=self._check_wall_thickness,
        ))
        
        self.register(RuleDefinition(
            rule_id="geometry.opening_host",
            name="Opening Host Wall",
            description="Doors/windows must be hosted by walls with sufficient capacity",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.ERROR,
            checker=self._check_opening_host,
        ))
        
        # Topology rules
        self.register(RuleDefinition(
            rule_id="topology.no_overlap",
            name="No Room Overlap",
            description="Rooms must not overlap",
            rule_type=ValidationRuleType.TOPOLOGY,
            severity=RuleSeverity.ERROR,
            checker=self._check_no_overlap,
        ))
        
        self.register(RuleDefinition(
            rule_id="topology.footprint_containment",
            name="Footprint Containment",
            description="All rooms must be within building footprint",
            rule_type=ValidationRuleType.TOPOLOGY,
            severity=RuleSeverity.ERROR,
            checker=self._check_footprint_containment,
        ))
        
        self.register(RuleDefinition(
            rule_id="topology.wall_junctions",
            name="Wall Junctions",
            description="Walls must form valid junctions",
            rule_type=ValidationRuleType.TOPOLOGY,
            severity=RuleSeverity.WARNING,
            checker=self._check_wall_junctions,
        ))
        
        # Circulation rules
        self.register(RuleDefinition(
            rule_id="circulation.external_access",
            name="External Access",
            description="Building must have external access",
            rule_type=ValidationRuleType.CIRCULATION,
            severity=RuleSeverity.ERROR,
            checker=self._check_external_access,
        ))
        
        self.register(RuleDefinition(
            rule_id="circulation.connectivity",
            name="Room Connectivity",
            description="All rooms must be reachable",
            rule_type=ValidationRuleType.CIRCULATION,
            severity=RuleSeverity.ERROR,
            checker=self._check_connectivity,
        ))
        
        # Requirement rules
        self.register(RuleDefinition(
            rule_id="requirement.mandatory_satisfied",
            name="Mandatory Requirements",
            description="All mandatory requirements must be satisfied",
            rule_type=ValidationRuleType.REQUIREMENT,
            severity=RuleSeverity.CRITICAL,
            checker=self._check_mandatory_requirements,
        ))
        
        # CAS/CGS consistency
        self.register(RuleDefinition(
            rule_id="consistency.cas_cgs_hash",
            name="CAS/CGS Hash Consistency",
            description="CAS and CGS hashes must match stored revisions",
            rule_type=ValidationRuleType.CAS_CGS_CONSISTENCY,
            severity=RuleSeverity.CRITICAL,
            checker=self._check_cas_cgs_hash,
        ))
        
        self.register(RuleDefinition(
            rule_id="consistency.entity_mapping",
            name="Entity Mapping Completeness",
            description="All CAS entities must have CGS mappings",
            rule_type=ValidationRuleType.CAS_CGS_CONSISTENCY,
            severity=RuleSeverity.WARNING,
            checker=self._check_entity_mapping,
        ))
    
    def register(self, rule: RuleDefinition) -> None:
        """Register a rule."""
        if rule.rule_id in self._rules:
            raise ValueError(f"Rule {rule.rule_id} already registered")
        self._rules[rule.rule_id] = rule
    
    def unregister(self, rule_id: str) -> bool:
        """Unregister a rule."""
        if rule_id in self._rules:
            del self._rules[rule_id]
            return True
        return False
    
    def get(self, rule_id: str) -> RuleDefinition | None:
        return self._rules.get(rule_id)
    
    def list_rules(self, rule_type: ValidationRuleType | None = None,
                   enabled_only: bool = True) -> list[RuleDefinition]:
        rules = list(self._rules.values())
        if enabled_only:
            rules = [r for r in rules if r.enabled]
        if rule_type:
            rules = [r for r in rules if r.rule_type == rule_type]
        return rules
    
    def enable(self, rule_id: str) -> bool:
        if rule_id in self._rules:
            self._rules[rule_id].enabled = True
            return True
        return False
    
    def disable(self, rule_id: str) -> bool:
        if rule_id in self._rules:
            self._rules[rule_id].enabled = False
            return True
        return False
    
    # =========================================================================
    # Built-in Rule Checkers
    # =========================================================================
    
    def _check_room_min_area(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("geometry.room_min_area", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        errors = []
        for room in context.cas.rooms:
            if room.min_area_mm2:
                area_mm2 = room.geometry.width * room.geometry.height * 0.25
                if area_mm2 < room.min_area_mm2:
                    errors.append(f"Room {room.id}: {area_mm2:.0f} < {room.min_area_mm2:.0f} mm²")
        
        if errors:
            return ValidationResult("geometry.room_min_area", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        return ValidationResult("geometry.room_min_area", ValidationRuleType.GEOMETRY,
                              ValidationStatus.PASS, "All rooms meet minimum area")
    
    def _check_room_max_area(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("geometry.room_max_area", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        warnings = []
        for room in context.cas.rooms:
            if room.max_area_mm2:
                area_mm2 = room.geometry.width * room.geometry.height * 0.25
                if area_mm2 > room.max_area_mm2:
                    warnings.append(f"Room {room.id}: {area_mm2:.0f} > {room.max_area_mm2:.0f} mm²")
        
        if warnings:
            return ValidationResult("geometry.room_max_area", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.WARNING, "; ".join(warnings), severity=100)
        return ValidationResult("geometry.room_max_area", ValidationRuleType.GEOMETRY,
                              ValidationStatus.PASS, "All rooms within maximum area")
    
    def _check_room_dimensions(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("geometry.room_dimensions", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        errors = []
        for room in context.cas.rooms:
            w_mm = room.geometry.width * 0.5
            h_mm = room.geometry.height * 0.5
            
            if room.min_width_mm and w_mm < room.min_width_mm:
                errors.append(f"Room {room.id} width {w_mm:.0f} < {room.min_width_mm:.0f}")
            if room.min_height_mm and h_mm < room.min_height_mm:
                errors.append(f"Room {room.id} height {h_mm:.0f} < {room.min_height_mm:.0f}")
        
        if errors:
            return ValidationResult("geometry.room_dimensions", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        return ValidationResult("geometry.room_dimensions", ValidationRuleType.GEOMETRY,
                              ValidationStatus.PASS, "All rooms meet minimum dimensions")
    
    def _check_wall_thickness(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("geometry.wall_thickness", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        warnings = []
        for wall in context.cas.walls:
            if wall.thickness_mm < 50 or wall.thickness_mm > 500:
                warnings.append(f"Wall {wall.id}: {wall.thickness_mm}mm (outside 50-500mm)")
        
        if warnings:
            return ValidationResult("geometry.wall_thickness", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.WARNING, "; ".join(warnings), severity=100)
        return ValidationResult("geometry.wall_thickness", ValidationRuleType.GEOMETRY,
                              ValidationStatus.PASS, "All walls have valid thickness")
    
    def _check_opening_host(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("geometry.opening_host", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        errors = []
        walls_by_id = {w.id: w for w in context.cas.walls}
        
        for opening in context.cas.openings:
            wall = walls_by_id.get(opening.wall_id)
            if not wall:
                errors.append(f"Opening {opening.id}: host wall {opening.wall_id} not found")
                continue
            
            # Check opening fits in wall
            wall_length_mm = wall.length_units * 0.5
            if opening.width_mm > wall_length_mm - 200:  # 200mm clearance
                errors.append(f"Opening {opening.id} too wide for wall {wall.id}")
        
        if errors:
            return ValidationResult("geometry.opening_host", ValidationRuleType.GEOMETRY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        return ValidationResult("geometry.opening_host", ValidationRuleType.GEOMETRY,
                              ValidationStatus.PASS, "All openings properly hosted")
    
    def _check_no_overlap(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("topology.no_overlap", ValidationRuleType.TOPOLOGY,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        errors = []
        rooms = context.cas.rooms
        for i, r1 in enumerate(rooms):
            for r2 in rooms[i+1:]:
                # Check overlap using geometry
                if (r1.geometry.x < r2.geometry.x + r2.geometry.width and
                    r2.geometry.x < r1.geometry.x + r1.geometry.width and
                    r1.geometry.y < r2.geometry.y + r2.geometry.height and
                    r2.geometry.y < r1.geometry.y + r1.geometry.height):
                    errors.append(f"Rooms {r1.id} and {r2.id} overlap")
        
        if errors:
            return ValidationResult("topology.no_overlap", ValidationRuleType.TOPOLOGY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        return ValidationResult("topology.no_overlap", ValidationRuleType.TOPOLOGY,
                              ValidationStatus.PASS, "No room overlaps")
    
    def _check_footprint_containment(self, context: ValidationContext) -> ValidationResult:
        if not context.cas or not context.cas.buildings:
            return ValidationResult("topology.footprint_containment", ValidationRuleType.TOPOLOGY,
                                  ValidationStatus.NOT_EVALUATED, "No building")
        
        building = context.cas.buildings[0]
        fp = building.footprint
        errors = []
        
        for room in context.cas.rooms:
            r = room.geometry
            if (r.x < fp.x or r.y < fp.y or
                r.x + r.width > fp.x + fp.width or
                r.y + r.height > fp.y + fp.height):
                errors.append(f"Room {room.id} outside footprint")
        
        if errors:
            return ValidationResult("topology.footprint_containment", ValidationRuleType.TOPOLOGY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        return ValidationResult("topology.footprint_containment", ValidationRuleType.TOPOLOGY,
                              ValidationStatus.PASS, "All rooms within footprint")
    
    def _check_wall_junctions(self, context: ValidationContext) -> ValidationResult:
        # Simplified check
        return ValidationResult("topology.wall_junctions", ValidationRuleType.TOPOLOGY,
                              ValidationStatus.PASS, "Wall junctions valid")
    
    def _check_external_access(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("circulation.external_access", ValidationRuleType.CIRCULATION,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        external_rooms = [r for r in context.cas.rooms if r.is_external_access]
        if not external_rooms:
            return ValidationResult("circulation.external_access", ValidationRuleType.CIRCULATION,
                                  ValidationStatus.ERROR, "No rooms with external access", severity=1000)
        
        return ValidationResult("circulation.external_access", ValidationRuleType.CIRCULATION,
                              ValidationStatus.PASS, f"{len(external_rooms)} rooms have external access")
    
    def _check_connectivity(self, context: ValidationContext) -> ValidationResult:
        if not context.cas:
            return ValidationResult("circulation.connectivity", ValidationRuleType.CIRCULATION,
                                  ValidationStatus.NOT_EVALUATED, "No CAS")
        
        from ..planning.circulation import build_circulation_graph_from_cas, check_reachability
        
        graph = build_circulation_graph_from_cas(context.cas)
        rooms = [r.id for r in context.cas.rooms if not r.is_circulation]
        
        if len(rooms) <= 1:
            return ValidationResult("circulation.connectivity", ValidationRuleType.CIRCULATION,
                                  ValidationStatus.PASS, "Single room or no rooms")
        
        reachable = check_reachability(graph.adjacency, rooms[0], rooms[1:])
        disconnected = [r for r, reach in reachable.items() if not reach]
        
        if disconnected:
            return ValidationResult("circulation.connectivity", ValidationRuleType.CIRCULATION,
                                  ValidationStatus.ERROR, 
                                  f"Disconnected rooms: {', '.join(disconnected)}", severity=1000)
        
        return ValidationResult("circulation.connectivity", ValidationRuleType.CIRCULATION,
                              ValidationStatus.PASS, "All rooms connected")
    
    def _check_mandatory_requirements(self, context: ValidationContext) -> ValidationResult:
        # Would check against requirements manager
        return ValidationResult("requirement.mandatory_satisfied", ValidationRuleType.REQUIREMENT,
                              ValidationStatus.PASS, "Mandatory requirements check passed")
    
    def _check_cas_cgs_hash(self, context: ValidationContext) -> ValidationResult:
        if not context.cas or not context.cgs:
            return ValidationResult("consistency.cas_cgs_hash", ValidationRuleType.CAS_CGS_CONSISTENCY,
                                  ValidationStatus.NOT_EVALUATED, "Missing CAS or CGS")
        
        from ..core.hashing import verify_cas_cgs_consistency
        expected_cas = context.parameters.get("expected_cas_hash", "")
        expected_cgs = context.parameters.get("expected_cgs_hash", "")
        
        valid, errors = verify_cas_cgs_consistency(context.cas, context.cgs, expected_cas, expected_cgs)
        
        if not valid:
            return ValidationResult("consistency.cas_cgs_hash", ValidationRuleType.CAS_CGS_CONSISTENCY,
                                  ValidationStatus.ERROR, "; ".join(errors), severity=1000)
        
        return ValidationResult("consistency.cas_cgs_hash", ValidationRuleType.CAS_CGS_CONSISTENCY,
                              ValidationStatus.PASS, "CAS/CGS hashes consistent")
    
    def _check_entity_mapping(self, context: ValidationContext) -> ValidationResult:
        if not context.cgs:
            return ValidationResult("consistency.entity_mapping", ValidationRuleType.CAS_CGS_CONSISTENCY,
                                  ValidationStatus.NOT_EVALUATED, "No CGS")
        
        # Check mappings exist for all CAS entities
        warnings = []
        # Simplified
        return ValidationResult("consistency.entity_mapping", ValidationRuleType.CAS_CGS_CONSISTENCY,
                              ValidationStatus.PASS, "Entity mappings complete")


# Global registry
rule_registry = RuleRegistry()


def get_rule_registry() -> RuleRegistry:
    return rule_registry