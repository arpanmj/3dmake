"""Regulatory rule definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from enum import Enum
from uuid import uuid4


class RuleCategory(str, Enum):
    """Regulatory rule categories."""
    BUILDING_CODE = "building_code"
    FIRE_SAFETY = "fire_safety"
    ACCESSIBILITY = "accessibility"
    STRUCTURAL = "structural"
    ENERGY = "energy"
    ZONING = "zoning"
    ENVIRONMENTAL = "environmental"
    PLUMBING = "plumbing"
    ELECTRICAL = "electrical"
    MECHANICAL = "mechanical"


class RuleSeverity(str, Enum):
    """Rule severity."""
    MANDATORY = "mandatory"
    RECOMMENDED = "recommended"
    ADVISORY = "advisory"


class ApplicabilityType(str, Enum):
    """Rule applicability."""
    ALWAYS = "always"
    CONDITIONAL = "conditional"
    PROJECT_SPECIFIC = "project_specific"


@dataclass
class RegulatoryRule:
    """Single regulatory rule."""
    rule_id: str = field(default_factory=lambda: str(uuid4()))
    code: str = ""  # e.g., "NBC-2020-4.2.1"
    name: str = ""
    description: str = ""
    category: RuleCategory = RuleCategory.BUILDING_CODE
    severity: RuleSeverity = RuleSeverity.MANDATORY
    applicability: ApplicabilityType = ApplicabilityType.ALWAYS
    jurisdiction: str = ""  # e.g., "NP-KTM", "US-CA", "INTERNATIONAL"
    source_document: str = ""
    section_reference: str = ""
    effective_date: str = ""  # ISO date
    expiry_date: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)  # Rule-specific parameters
    validation_method: str = "automated"  # automated, manual, professional_review
    requires_professional_review: bool = False
    related_rules: list[str] = field(default_factory=list)
    supersedes: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    
    def is_applicable(self, context: dict[str, Any]) -> bool:
        """Check if rule applies in given context."""
        if self.applicability == ApplicabilityType.ALWAYS:
            return True
        elif self.applicability == ApplicabilityType.CONDITIONAL:
            # Check conditions in parameters
            conditions = self.parameters.get("conditions", {})
            for key, expected in conditions.items():
                if context.get(key) != expected:
                    return False
            return True
        elif self.applicability == ApplicabilityType.PROJECT_SPECIFIC:
            project_types = self.parameters.get("project_types", [])
            return context.get("project_type") in project_types
        return False
    
    def validate(self, context: dict[str, Any]) -> tuple[bool, list[str]]:
        """Validate rule against context.
        
        Returns (passed, messages).
        """
        if not self.is_applicable(context):
            return True, ["Rule not applicable"]
        
        # This would be implemented per rule
        return True, ["Rule validation not implemented"]


@dataclass
class RuleSet:
    """Collection of regulatory rules."""
    ruleset_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    jurisdiction: str = ""
    version: str = "1.0"
    rules: list[RegulatoryRule] = field(default_factory=list)
    effective_date: str = ""
    description: str = ""
    
    def get_rules_for_category(self, category: RuleCategory) -> list[RegulatoryRule]:
        return [r for r in self.rules if r.category == category]
    
    def get_applicable_rules(self, context: dict[str, Any]) -> list[RegulatoryRule]:
        return [r for r in self.rules if r.is_applicable(context)]
    
    def add_rule(self, rule: RegulatoryRule) -> None:
        self.rules.append(rule)
    
    def remove_rule(self, rule_id: str) -> bool:
        for i, r in enumerate(self.rules):
            if r.rule_id == rule_id:
                self.rules.pop(i)
                return True
        return False


class RuleRegistry:
    """Registry for regulatory rule sets."""
    
    def __init__(self):
        self._rulesets: dict[str, RuleSet] = {}
    
    def register(self, ruleset: RuleSet) -> None:
        self._rulesets[ruleset.ruleset_id] = ruleset
    
    def get(self, ruleset_id: str) -> RuleSet | None:
        return self._rulesets.get(ruleset_id)
    
    def get_by_jurisdiction(self, jurisdiction: str) -> list[RuleSet]:
        return [rs for rs in self._rulesets.values() if rs.jurisdiction == jurisdiction]
    
    def list_all(self) -> list[RuleSet]:
        return list(self._rulesets.values())


# Global registry
rule_registry = RuleRegistry()


def create_rule_registry() -> RuleRegistry:
    return RuleRegistry()