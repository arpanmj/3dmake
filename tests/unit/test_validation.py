"""Tests for validation engine and rules."""

import pytest
from datetime import datetime
from uuid import uuid4

from ai_architect.validation.engine import (
    ValidationEngine, ValidationRule, ValidationRuleType, ValidationStatus,
    ValidationContext, ValidationResult, ValidationEvidence,
    create_default_engine
)
from ai_architect.core.validation import (
    CASReferenceIntegrityRule, CASHashConsistencyRule, CGSHashConsistencyRule,
    RoomDimensionRule, WallTopologyRule
)
from ai_architect.validation.rules import RuleRegistry, RuleDefinition, RuleSeverity, rule_registry
from ai_architect.core.entities import (
    CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, EntityType,
    OpeningType, RequirementEntity, RequirementType, RequirementClassification,
    ValidationStatus as EntityValidationStatus
)
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.core.entities import ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity, OpeningEntity, Rectangle2D, Point2D
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager


class TestValidationEngine:
    def test_create_engine(self):
        engine = ValidationEngine()
        assert len(engine._rules) == 0

    def test_register_rule(self):
        engine = ValidationEngine()
        
        class TestRule(ValidationRule):
            def validate(self, context):
                return self._make_result(ValidationStatus.PASS, "Test passed")
        
        rule = TestRule("test.rule", ValidationRuleType.GEOMETRY, "Test rule")
        engine.register_rule(rule)
        assert len(engine._rules) == 1
        assert engine.get_rule("test.rule") == rule

    def test_unregister_rule(self):
        engine = ValidationEngine()
        
        class TestRule(ValidationRule):
            def validate(self, context):
                return self._make_result(ValidationStatus.PASS, "Test passed")
        
        rule = TestRule("test.rule", ValidationRuleType.GEOMETRY, "Test rule")
        engine.register_rule(rule)
        assert engine.unregister_rule("test.rule")
        assert not engine.unregister_rule("nonexistent")

    def test_validate_all(self):
        engine = ValidationEngine()
        
        class PassRule(ValidationRule):
            def validate(self, context):
                return self._make_result(ValidationStatus.PASS, "Passed")
        
        class FailRule(ValidationRule):
            def validate(self, context):
                return self._make_result(ValidationStatus.ERROR, "Failed")
        
        engine.register_rule(PassRule("pass.rule", ValidationRuleType.GEOMETRY, "Pass"))
        engine.register_rule(FailRule("fail.rule", ValidationRuleType.GEOMETRY, "Fail"))
        
        context = ValidationContext()
        results = engine.validate(context)
        
        assert len(results) == 2
        # Should be sorted by severity (ERROR first)
        assert results[0].status == ValidationStatus.ERROR
        assert results[1].status == ValidationStatus.PASS

    def test_validate_specific_rules(self):
        engine = ValidationEngine()
        
        class TestRule(ValidationRule):
            def validate(self, context):
                return self._make_result(ValidationStatus.PASS, "Passed")
        
        engine.register_rule(TestRule("rule1", ValidationRuleType.GEOMETRY, "Rule 1"))
        engine.register_rule(TestRule("rule2", ValidationRuleType.GEOMETRY, "Rule 2"))
        
        context = ValidationContext()
        results = engine.validate(context, rule_ids=["rule1"])
        assert len(results) == 1
        assert results[0].rule_id == "rule1"


class TestValidationRules:
    def test_cas_reference_integrity_rule_pass(self):
        from ai_architect.core.cas import CASManager
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        # Add a valid building
        from ai_architect.core.entities import BuildingEntity, Rectangle2D
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="rev-1",
            project_id=cas.project.id, name="Building",
            footprint=Rectangle2D(x=0, y=0, width=10000, height=10000)
        )
        cas.buildings.append(building)
        
        rule = CASReferenceIntegrityRule()
        context = ValidationContext(cas=cas)
        result = rule.validate(context)
        assert result.status == ValidationStatus.PASS

    def test_cas_reference_integrity_rule_fail(self):
        from ai_architect.core.cas import CASManager
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        # Add building with invalid project reference
        from ai_architect.core.entities import BuildingEntity, Rectangle2D
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="rev-1",
            project_id="nonexistent", name="Building",
            footprint=Rectangle2D(x=0, y=0, width=10000, height=10000)
        )
        cas.buildings.append(building)
        
        rule = CASReferenceIntegrityRule()
        context = ValidationContext(cas=cas)
        result = rule.validate(context)
        assert result.status == ValidationStatus.ERROR

    def test_cas_hash_consistency_rule(self):
        from ai_architect.core.cas import CASManager
        from ai_architect.core.hashing import hash_cas
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        cas_hash = hash_cas(cas)
        
        rule = CASHashConsistencyRule()
        context = ValidationContext(cas=cas, parameters={"expected_cas_hash": cas_hash})
        result = rule.validate(context)
        assert result.status == ValidationStatus.PASS

    def test_cas_hash_consistency_rule_fail(self):
        from ai_architect.core.cas import CASManager
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        rule = CASHashConsistencyRule()
        context = ValidationContext(cas=cas, parameters={"expected_cas_hash": "wrong_hash"})
        result = rule.validate(context)
        assert result.status == ValidationStatus.ERROR

    def test_room_dimension_rule(self):
        from ai_architect.core.cas import CASManager
        from ai_architect.core.entities import RoomEntity, Rectangle2D
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        # Add building and floor
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="rev-1",
            project_id=cas.project.id, name="Building",
            footprint=Rectangle2D(x=0, y=0, width=10000, height=10000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(id="f1", entity_type="floor", revision_id="rev-1",
                           building_id="b1", level=0, name="Ground",
                           height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=10000, height=10000))
        cas.floors.append(floor)
        
        # Room meeting min dimensions
        room1 = RoomEntity(
            id="r1", entity_type="room", revision_id="rev-1",
            floor_id="f1", name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000),
            min_area_mm2=12_000_000,
        )
        
        # Room violating min dimensions
        room2 = RoomEntity(
            id="r2", entity_type="room", revision_id="rev-1",
            floor_id="f1", name="Bedroom", room_type="bedroom",
            geometry=Rectangle2D(x=1000, y=1000, width=2000, height=2000),
            min_width_mm=3000, min_height_mm=3000, min_area_mm2=12_000_000
        )
        
        cas.rooms.extend([room1, room2])
        
        rule = RoomDimensionRule()
        context = ValidationContext(cas=cas)
        result = rule.validate(context)
        
        # room2 violates min_width and min_height
        assert result.status == ValidationStatus.WARNING


class TestRuleRegistry:
    def test_register_and_get_rule(self):
        registry = RuleRegistry()
        
        from ai_architect.validation.rules import RuleDefinition
        from ai_architect.validation.engine import ValidationRuleType
        
        rule = RuleDefinition(
            rule_id="test.rule",
            name="Test Rule",
            description="Test",
            rule_type=ValidationRuleType.GEOMETRY,
            severity=RuleSeverity.ERROR,
            checker=lambda ctx: None,
        )
        
        registry.register(rule)
        assert registry.get("test.rule") == rule
        
        with pytest.raises(ValueError):
            registry.register(rule)  # Duplicate

    def test_unregister_rule(self):
        registry = RuleRegistry()
        
        from ai_architect.validation.rules import RuleDefinition
        from ai_architect.validation.engine import ValidationRuleType
        
        rule = RuleDefinition(
            rule_id="test.rule",
            name="Test Rule",
            description="Test",
            rule_type=ValidationRuleType.GEOMETRY,
            checker=lambda ctx: None,
        )
        
        registry.register(rule)
        assert registry.unregister("test.rule")
        assert not registry.unregister("nonexistent")

    def test_list_rules(self):
        registry = RuleRegistry()
        
        from ai_architect.validation.rules import RuleDefinition
        from ai_architect.validation.engine import ValidationRuleType
        
        rule1 = RuleDefinition("r1", "Rule 1", "Desc", ValidationRuleType.GEOMETRY, checker=lambda c: None)
        rule2 = RuleDefinition("r2", "Rule 2", "Desc", ValidationRuleType.REQUIREMENT, checker=lambda c: None)
        
        registry.register(rule1)
        registry.register(rule2)
        
        rules = registry.list_rules()
        assert len(rules) == 2
        
        geo_rules = registry.list_rules(rule_type="geometry")
        assert len(geo_rules) == 1
        
        req_rules = registry.list_rules(rule_type="requirement")
        assert len(req_rules) == 1

    def test_enable_disable(self):
        registry = RuleRegistry()
        
        from ai_architect.validation.rules import RuleDefinition
        from ai_architect.validation.engine import ValidationRuleType
        
        rule = RuleDefinition("r1", "Rule 1", "Desc", "geometry", checker=lambda c: None)
        registry.register(rule)
        
        assert registry.disable("r1")
        assert not registry.get("r1").enabled
        
        assert registry.enable("r1")
        assert registry.get("r1").enabled


class TestBuiltinRules:
    def test_room_min_area_rule(self):
        rule = rule_registry.get("geometry.room_min_area")
        assert rule is not None
        assert rule.severity.value == "error"

    def test_room_max_area_rule(self):
        rule = rule_registry.get("geometry.room_max_area")
        assert rule is not None
        assert rule.severity.value == "warning"

    def test_no_overlap_rule(self):
        rule = rule_registry.get("topology.no_overlap")
        assert rule is not None
        assert rule.severity.value == "error"

    def test_footprint_containment_rule(self):
        rule = rule_registry.get("topology.footprint_containment")
        assert rule is not None
        assert rule.severity.value == "error"

    def test_external_access_rule(self):
        rule = rule_registry.get("circulation.external_access")
        assert rule is not None
        assert rule.severity.value == "error"

    def test_connectivity_rule(self):
        rule = rule_registry.get("circulation.connectivity")
        assert rule is not None
        assert rule.severity.value == "error"