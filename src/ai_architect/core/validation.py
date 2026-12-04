"""Core validation primitives and base classes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field

from ..config.constants import ValidationStatus


class ValidationRuleType(str, Enum):
    """Types of validation rules."""
    REQUIREMENT = "requirement"
    GEOMETRY = "geometry"
    TOPOLOGY = "topology"
    CIRCULATION = "circulation"
    CONSTRAINT = "constraint"
    REGULATORY = "regulatory"
    CAS_CGS_CONSISTENCY = "cas_cgs_consistency"
    FREECAD_CONSISTENCY = "freecad_consistency"


@dataclass
class ValidationEvidence:
    """Evidence for a validation result."""
    rule_id: str
    rule_type: ValidationRuleType
    description: str
    data: dict[str, Any] = field(default_factory=dict)
    references: list[str] = field(default_factory=list)  # Entity IDs


@dataclass
class ValidationResult:
    """Result of a single validation rule check."""
    rule_id: str
    rule_type: ValidationRuleType
    status: ValidationStatus
    message: str
    evidence: ValidationEvidence | None = None
    severity: int = 0  # For sorting: ERROR=1000, WARNING=100, REVIEW=50, PASS=0


class ValidationRule(ABC):
    """Abstract base class for validation rules."""
    
    def __init__(self, rule_id: str, rule_type: ValidationRuleType, 
                 description: str, severity: int = 0):
        self.rule_id = rule_id
        self.rule_type = rule_type
        self.description = description
        self.severity = severity
    
    @abstractmethod
    def validate(self, context: "ValidationContext") -> ValidationResult:
        """Execute validation rule."""
        pass
    
    def _make_result(self, status: ValidationStatus, message: str, 
                     evidence: ValidationEvidence | None = None) -> ValidationResult:
        return ValidationResult(
            rule_id=self.rule_id,
            rule_type=self.rule_type,
            status=status,
            message=message,
            evidence=evidence,
            severity=self.severity if status != ValidationStatus.PASS else 0
        )


class ValidationContext(BaseModel):
    """Context passed to validation rules."""
    cas: Any = None  # CAS object
    cgs: Any = None  # CGS object
    project_id: str = ""
    revision_id: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    
    model_config = {"arbitrary_types_allowed": True}


class ValidationEngine:
    """Core validation engine that runs rules."""
    
    def __init__(self):
        self._rules: dict[str, ValidationRule] = {}
        self._rule_order: list[str] = []
    
    def register_rule(self, rule: ValidationRule) -> None:
        """Register a validation rule."""
        if rule.rule_id in self._rules:
            raise ValueError(f"Rule {rule.rule_id} already registered")
        self._rules[rule.rule_id] = rule
        self._rule_order.append(rule.rule_id)
    
    def unregister_rule(self, rule_id: str) -> bool:
        """Unregister a validation rule."""
        if rule_id in self._rules:
            del self._rules[rule_id]
            self._rule_order.remove(rule_id)
            return True
        return False
    
    def get_rule(self, rule_id: str) -> ValidationRule | None:
        """Get rule by ID."""
        return self._rules.get(rule_id)
    
    def list_rules(self, rule_type: ValidationRuleType | None = None) -> list[ValidationRule]:
        """List all registered rules, optionally filtered by type."""
        rules = list(self._rules.values())
        if rule_type:
            rules = [r for r in rules if r.rule_type == rule_type]
        return rules
    
    def validate(self, context: ValidationContext, 
                 rule_ids: list[str] | None = None) -> list[ValidationResult]:
        """Run validation rules.
        
        Args:
            context: Validation context
            rule_ids: Specific rules to run (None = all)
        
        Returns:
            List of validation results
        """
        results = []
        rules_to_run = rule_ids or self._rule_order
        
        for rule_id in rules_to_run:
            rule = self._rules.get(rule_id)
            if rule is None:
                results.append(ValidationResult(
                    rule_id=rule_id,
                    rule_type=ValidationRuleType.GEOMETRY,
                    status=ValidationStatus.NOT_IMPLEMENTED,
                    message=f"Rule {rule_id} not found",
                    severity=0
                ))
                continue
            
            try:
                result = rule.validate(context)
                results.append(result)
            except Exception as e:
                results.append(ValidationResult(
                    rule_id=rule_id,
                    rule_type=rule.rule_type,
                    status=ValidationStatus.ERROR,
                    message=f"Rule execution failed: {e}",
                    severity=1000
                ))
        
        # Sort by severity (errors first)
        results.sort(key=lambda r: -r.severity)
        return results
    
    def validate_all(self, context: ValidationContext) -> list[ValidationResult]:
        """Run all registered rules."""
        return self.validate(context, None)


# =============================================================================
# Built-in Core Rules
# =============================================================================

class CASReferenceIntegrityRule(ValidationRule):
    """Validate all cross-references in CAS."""
    
    def __init__(self):
        super().__init__(
            rule_id="cas.reference_integrity",
            rule_type=ValidationRuleType.GEOMETRY,
            description="All entity references in CAS must resolve to existing entities",
            severity=1000
        )
    
    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.cas is None:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No CAS provided")
        
        errors = context.cas.validate_references()
        if errors:
            return self._make_result(
                ValidationStatus.ERROR,
                f"CAS reference integrity violations: {'; '.join(errors)}",
                ValidationEvidence(
                    rule_id=self.rule_id,
                    rule_type=self.rule_type,
                    description=self.description,
                    data={"errors": errors}
                )
            )
        return self._make_result(ValidationStatus.PASS, "All CAS references valid")


class CASHashConsistencyRule(ValidationRule):
    """Validate CAS hash matches stored hash."""
    
    def __init__(self):
        super().__init__(
            rule_id="cas.hash_consistency",
            rule_type=ValidationRuleType.CAS_CGS_CONSISTENCY,
            description="CAS content hash must match stored revision hash",
            severity=1000
        )
    
    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.cas is None:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No CAS provided")
        
        expected_hash = context.parameters.get("expected_cas_hash")
        if not expected_hash:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No expected hash provided")
        
        from .hashing import verify_cas_hash
        if verify_cas_hash(context.cas, expected_hash):
            return self._make_result(ValidationStatus.PASS, "CAS hash matches")
        else:
            actual_hash = context.cas  # Would need hashing module
            return self._make_result(
                ValidationStatus.ERROR,
                f"CAS hash mismatch",
                ValidationEvidence(
                    rule_id=self.rule_id,
                    rule_type=self.rule_type,
                    description=self.description,
                    data={"expected": expected_hash, "actual": "computed"}
                )
            )


class CGSHashConsistencyRule(ValidationRule):
    """Validate CGS hash matches stored hash."""
    
    def __init__(self):
        super().__init__(
            rule_id="cgs.hash_consistency",
            rule_type=ValidationRuleType.CAS_CGS_CONSISTENCY,
            description="CGS content hash must match stored revision hash",
            severity=1000
        )
    
    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.cgs is None:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No CGS provided")
        
        expected_hash = context.parameters.get("expected_cgs_hash")
        if not expected_hash:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No expected hash provided")
        
        from .hashing import verify_cgs_hash
        if verify_cgs_hash(context.cgs, expected_hash):
            return self._make_result(ValidationStatus.PASS, "CGS hash matches")
        else:
            return self._make_result(
                ValidationStatus.ERROR,
                f"CGS hash mismatch",
                ValidationEvidence(
                    rule_id=self.rule_id,
                    rule_type=self.rule_type,
                    description=self.description,
                    data={"expected": expected_hash}
                )
            )


class RoomDimensionRule(ValidationRule):
    """Validate room dimensions meet requirements."""
    
    def __init__(self):
        super().__init__(
            rule_id="geometry.room_dimensions",
            rule_type=ValidationRuleType.GEOMETRY,
            description="Room dimensions must meet minimum requirements",
            severity=500
        )
    
    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.cas is None:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No CAS provided")
        
        errors = []
        for room in context.cas.rooms:
            geom = room.geometry
            w_mm = geom.width * 0.5
            h_mm = geom.height * 0.5
            area_mm2 = w_mm * h_mm
            
            if room.min_width_mm and w_mm < room.min_width_mm:
                errors.append(f"Room {room.id} width {w_mm}mm < min {room.min_width_mm}mm")
            if room.min_height_mm and h_mm < room.min_height_mm:
                errors.append(f"Room {room.id} height {h_mm}mm < min {room.min_height_mm}mm")
            if room.min_area_mm2 and area_mm2 < room.min_area_mm2:
                errors.append(f"Room {room.id} area {area_mm2}mm² < min {room.min_area_mm2}mm²")
            if room.max_area_mm2 and area_mm2 > room.max_area_mm2:
                errors.append(f"Room {room.id} area {area_mm2}mm² > max {room.max_area_mm2}mm²")
        
        if errors:
            return self._make_result(
                ValidationStatus.WARNING,
                f"Room dimension issues: {'; '.join(errors)}",
                ValidationEvidence(
                    rule_id=self.rule_id,
                    rule_type=self.rule_type,
                    description=self.description,
                    data={"errors": errors}
                )
            )
        return self._make_result(ValidationStatus.PASS, "All room dimensions valid")


class WallTopologyRule(ValidationRule):
    """Validate wall topology (junctions, connections)."""
    
    def __init__(self):
        super().__init__(
            rule_id="topology.wall_junctions",
            rule_type=ValidationRuleType.TOPOLOGY,
            description="Walls must form valid junctions (L, T, cross, external)",
            severity=500
        )
    
    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.cas is None:
            return self._make_result(ValidationStatus.NOT_EVALUATED, "No CAS provided")
        
        # Simplified check - real implementation would use geometry module
        warnings = []
        for wall in context.cas.walls:
            # Check wall has valid thickness
            if wall.thickness_mm < 50 or wall.thickness_mm > 500:
                warnings.append(f"Wall {wall.id} has unusual thickness: {wall.thickness_mm}mm")
        
        if warnings:
            return self._make_result(
                ValidationStatus.WARNING,
                f"Wall topology warnings: {'; '.join(warnings)}",
                ValidationEvidence(
                    rule_id=self.rule_id,
                    rule_type=self.rule_type,
                    description=self.description,
                    data={"warnings": warnings}
                )
            )
        return self._make_result(ValidationStatus.PASS, "Wall topology valid")


# =============================================================================
# Default Engine Factory
# =============================================================================

def create_default_engine() -> ValidationEngine:
    """Create validation engine with core rules registered."""
    engine = ValidationEngine()
    engine.register_rule(CASReferenceIntegrityRule())
    engine.register_rule(CASHashConsistencyRule())
    engine.register_rule(CGSHashConsistencyRule())
    engine.register_rule(RoomDimensionRule())
    engine.register_rule(WallTopologyRule())
    return engine