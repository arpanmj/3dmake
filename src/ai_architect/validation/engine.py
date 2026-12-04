"""Validation engine and rule registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from enum import Enum
from datetime import datetime
from uuid import uuid4

from ..core.entities import CAS, CGS, ValidationStatus
from ..core.validation import ValidationEngine as CoreValidationEngine, ValidationContext, ValidationRule, ValidationRuleType, ValidationResult, ValidationEvidence
from ..requirements.manager import RequirementsManager
from ..planning.circulation import analyze_circulation, find_circulation_issues


class ValidationScope(str, Enum):
    """Validation scope."""
    QUICK = "quick"           # Fast checks only
    STANDARD = "standard"     # Normal validation
    COMPREHENSIVE = "comprehensive"  # All checks including slow ones


@dataclass
class ValidationReport:
    """Complete validation report."""
    report_id: str = field(default_factory=lambda: str(uuid4()))
    revision_id: str = ""
    scope: ValidationScope = ValidationScope.STANDARD
    results: list[ValidationResult] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    scope_parameters: dict[str, Any] = field(default_factory=dict)
    
    def add_result(self, result: ValidationResult) -> None:
        self.results.append(result)
        self._update_summary()
    
    def _update_summary(self) -> None:
        self.summary = {}
        for result in self.results:
            self.summary[result.status.value] = self.summary.get(result.status.value, 0) + 1
    
    def has_errors(self) -> bool:
        return any(r.status == ValidationStatus.ERROR for r in self.results)
    
    def has_warnings(self) -> bool:
        return any(r.status == ValidationStatus.WARNING for r in self.results)
    
    def get_blocking_results(self) -> list[ValidationResult]:
        """Get results that block approval."""
        return [r for r in self.results if r.status in [ValidationStatus.ERROR, ValidationStatus.REVIEW]]


class ValidationEngine:
    """High-level validation engine for architectural projects."""
    
    def __init__(self, requirements_manager: RequirementsManager | None = None):
        self.core_engine = CoreValidationEngine()
        self.requirements_manager = requirements_manager
        self._register_core_rules()
    
    def _register_core_rules(self) -> None:
        """Register core validation rules."""
        from ..core.validation import (
            CASReferenceIntegrityRule, CASHashConsistencyRule, 
            CGSHashConsistencyRule, RoomDimensionRule, WallTopologyRule
        )
        self.core_engine.register_rule(CASReferenceIntegrityRule())
        self.core_engine.register_rule(CASHashConsistencyRule())
        self.core_engine.register_rule(CGSHashConsistencyRule())
        self.core_engine.register_rule(RoomDimensionRule())
        self.core_engine.register_rule(WallTopologyRule())
    
    def validate_revision(self, revision_id: str, cas: CAS, cgs: CGS | None = None,
                          scope: ValidationScope = ValidationScope.STANDARD) -> ValidationReport:
        """Validate a complete revision."""
        report = ValidationReport(
            revision_id=revision_id,
            scope=scope,
        )
        
        # Prepare context
        context = ValidationContext(
            cas=cas,
            cgs=cgs,
            revision_id=revision_id,
            parameters={
                "expected_cas_hash": cas.__dict__.get("_stored_hash"),
                "expected_cgs_hash": cgs.__dict__.get("_stored_hash") if cgs else None,
            }
        )
        
        # Run core rules
        core_results = self.core_engine.validate_all(context)
        for result in core_results:
            report.add_result(result)
        
        # Run requirement validations
        if self.requirements_manager:
            req_set = self.requirements_manager.get_current_set()
            if req_set:
                from ..requirements.validator import RequirementsValidator
                validator = RequirementsValidator(self.requirements_manager)
                issues = validator.validate_all(cas, cgs, req_set)
                for issue in issues:
                    report.add_result(ValidationResult(
                        rule_id=f"req_{issue.requirement_id or 'general'}",
                        rule_type=ValidationRuleType.REQUIREMENT,
                        status=ValidationStatus.ERROR if issue.severity == "error" else ValidationStatus.WARNING,
                        message=issue.message,
                        evidence=ValidationEvidence(
                            rule_id=f"req_{issue.requirement_id}",
                            rule_type=ValidationRuleType.REQUIREMENT,
                            description=issue.message,
                        ),
                        severity=1000 if issue.severity == "error" else 100,
                    ))
        
        # Run circulation checks
        circ_issues = find_circulation_issues(cas)
        for issue in circ_issues:
            report.add_result(ValidationResult(
                rule_id=f"circ_{issue['type']}",
                rule_type=ValidationRuleType.CIRCULATION,
                status=ValidationStatus.ERROR if issue['severity'] == 'error' else ValidationStatus.WARNING,
                message=issue['message'],
                evidence=ValidationEvidence(
                    rule_id=f"circ_{issue['type']}",
                    rule_type=ValidationRuleType.CIRCULATION,
                    description=issue['message'],
                ),
                severity=1000 if issue['severity'] == 'error' else 100,
            ))
        
        # CAS/CGS consistency
        if cgs:
            from ..core.hashing import verify_cas_cgs_consistency
            valid, errors = verify_cas_cgs_consistency(
                cas, cgs, 
                context.parameters.get("expected_cas_hash", ""),
                context.parameters.get("expected_cgs_hash", "")
            )
            if not valid:
                for err in errors:
                    report.add_result(ValidationResult(
                        rule_id="cas_cgs_consistency",
                        rule_type=ValidationRuleType.CAS_CGS_CONSISTENCY,
                        status=ValidationStatus.ERROR,
                        message=err,
                        severity=1000,
                    ))
        
        return report
    
    def validate_quick(self, cas: CAS) -> ValidationReport:
        """Quick validation (subset of rules)."""
        return self.validate_revision("", cas, None, ValidationScope.QUICK)
    
    def validate_comprehensive(self, revision_id: str, cas: CAS, cgs: CGS,
                               requirements_manager: RequirementsManager) -> ValidationReport:
        """Comprehensive validation with all rules."""
        old_manager = self.requirements_manager
        self.requirements_manager = requirements_manager
        try:
            return self.validate_revision(revision_id, cas, cgs, ValidationScope.COMPREHENSIVE)
        finally:
            self.requirements_manager = old_manager


# =============================================================================
# Staleness Detection
# =============================================================================

def create_default_engine() -> ValidationEngine:
    """Create a validation engine with default settings."""
    return ValidationEngine()


class StalenessDetector:
    """Detects stale validations and approvals."""
    
    def __init__(self):
        pass
    
    def check_validation_staleness(self, validation_timestamp: str, 
                                   cas_hash: str, cgs_hash: str,
                                   current_cas_hash: str, current_cgs_hash: str) -> bool:
        """Check if validation is stale."""
        return cas_hash != current_cas_hash or (cgs_hash and cgs_hash != current_cgs_hash)
    
    def check_approval_staleness(self, approval_timestamp: str,
                                 cas_hash: str, cgs_hash: str | None,
                                 current_cas_hash: str, current_cgs_hash: str | None) -> bool:
        """Check if approval is stale."""
        return cas_hash != current_cas_hash or (cgs_hash and cgs_hash != current_cgs_hash)
    
    def check_artifact_staleness(self, artifact_path: str, stored_hash: str) -> bool:
        """Check if artifact file is stale."""
        import hashlib
        try:
            hasher = hashlib.sha256()
            with open(artifact_path, "rb") as f:
                while chunk := f.read(8192):
                    hasher.update(chunk)
            return hasher.hexdigest() != stored_hash
        except Exception:
            return True  # Treat missing/corrupt as stale