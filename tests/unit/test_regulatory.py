"""Tests for regulatory rules and checker."""

import pytest
from datetime import datetime
from uuid import uuid4

from ai_architect.regulatory.rules import (
    RegulatoryRule, RuleCategory, RuleSeverity, ApplicabilityType, RuleSet, RuleRegistry
)
from ai_architect.regulatory.nepal import (
    NepalJurisdiction, NepalBuildingCode,
    create_national_building_code_ruleset,
    create_ktm_bylaws_ruleset,
    create_lalitpur_bylaws_ruleset,
    get_nepal_rulesets,
    register_nepal_rules
)
from ai_architect.regulatory.checker import (
    RegulatoryChecker, RuleCheckResult, ComplianceReport
)
from ai_architect.planning.circulation import check_reachability, find_disconnected_rooms
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, SpaceEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, EntityType, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.entities import ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, SpaceEntity, WallEntity, OpeningEntity, Rectangle2D, Point2D, EntityType, OpeningType
from ai_architect.core.cas import CASManager
from ai_architect.regulatory.rules import RuleRegistry, RegulatoryRule, RuleCategory, RuleSeverity, ApplicabilityType, RuleSet
from ai_architect.regulatory.nepal import get_nepal_rulesets
from ai_architect.regulatory.checker import RegulatoryChecker, ComplianceReport
from ai_architect.config.constants import PRECISION_UNIT_MM
from unittest.mock import Mock


class TestRegulatoryRule:
    def test_creation(self):
        rule = RegulatoryRule(
            code="TEST-001",
            name="Test Rule",
            description="A test rule",
            category="building_code",
            severity="mandatory",
            applicability="always",
            jurisdiction="NP",
            source_document="Test Doc",
            section_reference="4.1",
            parameters={"min_value": 100},
            validation_method="automated",
            requires_professional_review=False,
        )
        assert rule.code == "TEST-001"
        assert rule.requires_professional_review == False

    def test_is_applicable_always(self):
        rule = RegulatoryRule(
            code="TEST-001", name="Test", description="Test",
            category="building_code", severity="mandatory",
            applicability="always", jurisdiction="NP",
            source_document="Test", section_reference="4.1"
        )
        assert rule.is_applicable({})
        assert rule.is_applicable({"any": "context"})

    def test_is_applicable_conditional(self):
        rule = RegulatoryRule(
            code="TEST-001", name="Test", description="Test",
            category="building_code", severity="mandatory",
            applicability="conditional", jurisdiction="NP",
            source_document="Test", section_reference="4.1",
            parameters={"conditions": {"building_type": "residential"}}
        )
        assert rule.is_applicable({"building_type": "residential"})
        assert not rule.is_applicable({"building_type": "commercial"})

    def test_is_applicable_project_specific(self):
        rule = RegulatoryRule(
            code="TEST-001", name="Test", description="Test",
            category="building_code", severity="mandatory",
            applicability="project_specific", jurisdiction="NP",
            source_document="Test", section_reference="4.1",
            parameters={"project_types": ["residential", "commercial"]}
        )
        assert rule.is_applicable({"project_type": "residential"})
        assert rule.is_applicable({"project_type": "commercial"})
        assert not rule.is_applicable({"project_type": "industrial"})

    def test_validate_not_implemented(self):
        rule = RegulatoryRule(
            code="TEST-001", name="Test", description="Test",
            category="building_code", severity="mandatory",
            applicability="always", jurisdiction="NP",
            source_document="Test", section_reference="4.1"
        )
        passed, messages = rule.validate({})
        assert passed == True
        assert "not implemented" in messages[0].lower()


class TestRuleSet:
    def test_create_ruleset(self):
        ruleset = RuleSet(
            name="Test Ruleset",
            jurisdiction="NP",
            version="1.0",
            effective_date="2024-01-01",
            description="Test ruleset"
        )
        assert ruleset.name == "Test Ruleset"
        assert ruleset.jurisdiction == "NP"

    def test_add_remove_rule(self):
        from ai_architect.regulatory.rules import RegulatoryRule
        
        ruleset = RuleSet(name="Test", jurisdiction="NP", version="1.0", effective_date="2024-01-01")
        
        rule = RegulatoryRule(
            code="TEST-001", name="Test Rule", description="Test",
            category="building_code", severity="mandatory",
            applicability="always", jurisdiction="NP",
            source_document="Test", section_reference="4.1"
        )
        
        ruleset.add_rule(rule)
        assert len(ruleset.rules) == 1
        
        assert ruleset.remove_rule(rule.rule_id)
        assert len(ruleset.rules) == 0
        assert not ruleset.remove_rule("nonexistent")

    def test_get_rules_for_category(self):
        from ai_architect.regulatory.rules import RegulatoryRule, RuleCategory
        
        ruleset = RuleSet(name="Test", jurisdiction="NP", version="1.0", effective_date="2024-01-01")
        
        rule1 = RegulatoryRule(
            code="TEST-001", name="Building Rule", description="Test",
            category=RuleCategory.BUILDING_CODE, severity="mandatory",
            applicability="always", jurisdiction="NP",
            source_document="Test", section_reference="4.1"
        )
        rule2 = RegulatoryRule(
            code="TEST-002", name="Fire Rule", description="Test",
            category=RuleCategory.FIRE_SAFETY, severity="mandatory",
            applicability="always", jurisdiction="NP",
            source_document="Test", section_reference="4.2"
        )
        
        ruleset.add_rule(rule1)
        ruleset.add_rule(rule2)
        
        building_rules = ruleset.get_rules_for_category(RuleCategory.BUILDING_CODE)
        assert len(building_rules) == 1
        assert building_rules[0].code == "TEST-001"
        
        fire_rules = ruleset.get_rules_for_category(RuleCategory.FIRE_SAFETY)
        assert len(fire_rules) == 1

    def test_get_applicable_rules(self):
        from ai_architect.regulatory.rules import RegulatoryRule, ApplicabilityType
        
        ruleset = RuleSet(name="Test", jurisdiction="NP", version="1.0", effective_date="2024-01-01")
        
        rule1 = RegulatoryRule(
            code="TEST-001", name="Always Rule", description="Test",
            category="building_code", severity="mandatory",
            applicability=ApplicabilityType.ALWAYS, jurisdiction="NP",
            source_document="Test", section_reference="4.1"
        )
        rule2 = RegulatoryRule(
            code="TEST-002", name="Conditional Rule", description="Test",
            category="building_code", severity="mandatory",
            applicability=ApplicabilityType.CONDITIONAL, jurisdiction="NP",
            source_document="Test", section_reference="4.2",
            parameters={"conditions": {"building_type": "residential"}}
        )
        
        ruleset.add_rule(rule1)
        ruleset.add_rule(rule2)
        
        # Context with residential building
        context = {"building_type": "residential"}
        applicable = ruleset.get_applicable_rules(context)
        assert len(applicable) == 2
        
        # Context with commercial building
        context = {"building_type": "commercial"}
        applicable = ruleset.get_applicable_rules(context)
        assert len(applicable) == 1  # Only the always rule


class TestRuleRegistry:
    def test_register_and_get_ruleset(self):
        registry = RuleRegistry()
        
        from ai_architect.regulatory.rules import RuleSet
        ruleset = RuleSet(name="Test", jurisdiction="NP", version="1.0", effective_date="2024-01-01")
        registry.register(ruleset)
        
        assert registry.get(ruleset.ruleset_id) == ruleset
        assert len(registry.list_all()) == 1

    def test_get_by_jurisdiction(self):
        registry = RuleRegistry()
        
        from ai_architect.regulatory.rules import RuleSet
        ruleset1 = RuleSet(name="NP Rules", jurisdiction="NP", version="1.0", effective_date="2024-01-01")
        ruleset2 = RuleSet(name="US Rules", jurisdiction="US", version="1.0", effective_date="2024-01-01")
        
        registry.register(ruleset1)
        registry.register(ruleset2)
        
        np_rulesets = registry.get_by_jurisdiction("NP")
        assert len(np_rulesets) == 1
        assert np_rulesets[0].jurisdiction == "NP"
        
        us_rulesets = registry.get_by_jurisdiction("US")
        assert len(us_rulesets) == 1


class TestNepalRulesets:
    def test_national_building_code_ruleset(self):
        ruleset = create_national_building_code_ruleset()
        
        assert ruleset.name == "Nepal National Building Code (NBC)"
        assert ruleset.jurisdiction == "NP"
        assert ruleset.version == "2020"
        assert len(ruleset.rules) > 0
        
        # Check for key rules
        codes = {r.code for r in ruleset.rules}
        assert "NBC-101-4.1" in codes  # Building Classification
        assert "NBC-101-5.2" in codes  # Minimum Plot Size
        assert "NBC-103-4.1" in codes  # Natural Lighting
        assert "NBC-103-4.2" in codes  # Natural Ventilation
        assert "NBC-104-4.1" in codes  # Staircase Width
        assert "NBC-105-5.1" in codes  # Seismic Zone Factor
        assert "NBC-105-6.2" in codes  # Importance Factor
        assert "NBC-106-5.1" in codes  # Minimum Concrete Grade
        assert "NBC-109-4.1" in codes  # Masonry Wall Thickness
        assert "NBC-111-4.1" in codes  # Water Supply
        assert "NBC-112-4.1" in codes  # Electrical Load

    def test_ktm_bylaws_ruleset(self):
        ruleset = create_ktm_bylaws_ruleset()
        
        assert ruleset.name == "Kathmandu Metropolitan City Building Bylaws"
        assert ruleset.jurisdiction == "NP-KTM"
        assert len(ruleset.rules) > 0
        
        codes = {r.code for r in ruleset.rules}
        assert "KTM-BL-12.1" in codes  # Ground Coverage
        assert "KTM-BL-12.2" in codes  # Floor Area Ratio
        assert "KTM-BL-13.1" in codes  # Building Height Limit
        assert "KTM-BL-14.1" in codes  # Front Setback
        assert "KTM-BL-14.2" in codes  # Side and Rear Setbacks
        assert "KTM-BL-15.1" in codes  # Parking Requirements

    def test_lalitpur_bylaws_ruleset(self):
        ruleset = create_lalitpur_bylaws_ruleset()
        
        assert ruleset.jurisdiction == "NP-LAL"
        codes = {r.code for r in ruleset.rules}
        assert "LAL-BL-12.1" in codes
        assert "LAL-BL-12.2" in codes

    def test_get_all_nepal_rulesets(self):
        rulesets = get_nepal_rulesets()
        assert len(rulesets) == 3  # National, KTM, Lalitpur


class TestRegulatoryChecker:
    def test_check_compliance(self):
        from ai_architect.core.entities import CAS, BuildingEntity, FloorEntity, RoomEntity, Rectangle2D, SpaceEntity, OpeningEntity
        from ai_architect.core.cas import CASManager
        from ai_architect.regulatory.checker import RegulatoryChecker
        from ai_architect.config.constants import OpeningType
        
        checker = RegulatoryChecker()
        
        # Create CAS
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.floors.append(floor)
        
        # Add rooms
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id="f1", name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=6000, height=5000)
        )
        cas.rooms.append(room)
        
        # Add walls
        from ai_architect.core.entities import WallEntity
        wall = WallEntity(
            id="w1", entity_type="wall", revision_id="test",
            floor_id="f1", wall_type="internal",
            start=Point2D(x=6000, y=0), end=Point2D(x=6000, y=20000),
            thickness_mm=200, height_mm=3000
        )
        cas.walls.append(wall)
        
        # Add door
        door = OpeningEntity(
            id="d1", entity_type="opening", revision_id="test",
            wall_id="w1", opening_type=OpeningType.DOOR,
            position_along_wall=0.5, width_mm=900, height_mm=2100
        )
        cas.openings.append(door)
        
        # Check compliance
        report = checker.check_compliance(cas, "NP")
        
        assert isinstance(report, ComplianceReport)
        assert report.jurisdiction == "NP"
        assert len(report.results) > 0
        assert "total" in report.summary
        
    def test_check_ktm_bylaws(self):
        from ai_architect.core.entities import CAS, BuildingEntity, FloorEntity, RoomEntity, Rectangle2D
        from ai_architect.core.cas import CASManager
        from ai_architect.regulatory.checker import RegulatoryChecker
        from ai_architect.config.constants import PRECISION_UNIT_MM
        
        checker = RegulatoryChecker()
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=44721, height=44721)  # ~2000 sqm
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=44721, height=44721)
        )
        cas.floors.append(floor)
        
        # Add some rooms
        for i, (name, w, h) in enumerate([("Living", 10000, 8000), ("Kitchen", 6000, 5000)]):
            room = RoomEntity(
                id=f"r{i}", entity_type="room", revision_id="test",
                floor_id="f1", name=name, room_type=name.lower(),
                geometry=Rectangle2D(x=0, y=0, width=w, height=h)
            )
            cas.rooms.append(room)
        
        report = checker.check_compliance(cas, "NP-KTM")
        
        assert isinstance(report, ComplianceReport)
        assert report.jurisdiction == "NP-KTM"


class TestComplianceReport:
    def test_add_result(self):
        from ai_architect.regulatory.checker import RuleCheckResult, RuleCategory, RuleSeverity
        
        report = ComplianceReport(
            report_id="r1", revision_id="rev-1",
            jurisdiction="NP", checked_at=datetime.utcnow().isoformat() + "Z"
        )
        
        result = RuleCheckResult(
            rule_id="r1", rule_code="NBC-101", rule_name="Test Rule",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=True, messages=["OK"]
        )
        
        report.add_result(result)
        assert report.summary["pass"] == 1
        
        result2 = RuleCheckResult(
            rule_id="r2", rule_code="NBC-102", rule_name="Test Rule 2",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=False, messages=["Failed"]
        )
        report.add_result(result2)
        assert report.summary["fail"] == 1
        assert report.summary["pass"] == 1

    def test_get_failed_mandatory(self):
        from ai_architect.regulatory.checker import RuleCheckResult, RuleCategory, RuleSeverity
        
        report = ComplianceReport(
            report_id="r1", revision_id="rev-1",
            jurisdiction="NP", checked_at=datetime.utcnow().isoformat() + "Z"
        )
        
        # Add passed mandatory
        report.add_result(RuleCheckResult(
            rule_id="r1", rule_code="R1", rule_name="Pass",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=True, messages=["OK"]
        ))
        
        # Add failed mandatory
        report.add_result(RuleCheckResult(
            rule_id="r2", rule_code="R2", rule_name="Fail",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=False, messages=["Failed"]
        ))
        
        # Add failed warning
        report.add_result(RuleCheckResult(
            rule_id="r3", rule_code="R3", rule_name="Warning Fail",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.WARNING,
            passed=False, messages=["Warning"]
        ))
        
        failed_mandatory = report.get_failed_mandatory()
        assert len(failed_mandatory) == 1
        assert failed_mandatory[0].rule_code == "R2"

    def test_get_professional_review_required(self):
        from ai_architect.regulatory.checker import RuleCheckResult, RuleCategory, RuleSeverity
        
        report = ComplianceReport(
            report_id="r1", revision_id="rev-1",
            jurisdiction="NP", checked_at=datetime.utcnow().isoformat() + "Z"
        )
        
        report.add_result(RuleCheckResult(
            rule_id="r1", rule_code="R1", rule_name="Seismic",
            category=RuleCategory.STRUCTURAL, severity=RuleSeverity.MANDATORY,
            passed=True, messages=["OK"], requires_professional_review=True
        ))
        
        prof_review = report.get_professional_review_required()
        assert len(prof_review) == 1
        assert prof_review[0].rule_code == "R1"

    def test_is_compliant(self):
        from ai_architect.regulatory.checker import RuleCheckResult, RuleCategory, RuleSeverity
        
        report = ComplianceReport(
            report_id="r1", revision_id="rev-1",
            jurisdiction="NP", checked_at=datetime.utcnow().isoformat() + "Z"
        )
        
        report.add_result(RuleCheckResult(
            rule_id="r1", rule_code="R1", rule_name="Pass",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=True, messages=["OK"]
        ))
        
        report.add_result(RuleCheckResult(
            rule_id="r2", rule_code="R2", rule_name="Warning",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.WARNING,
            passed=False, messages=["Warning"]
        ))
        
        assert report.is_compliant() == True  # Only warnings, no mandatory failures
        
        # Add mandatory failure
        report.add_result(RuleCheckResult(
            rule_id="r3", rule_code="R3", rule_name="Fail",
            category=RuleCategory.BUILDING_CODE, severity=RuleSeverity.MANDATORY,
            passed=False, messages=["Failed"]
        ))
        
        assert report.is_compliant() == False