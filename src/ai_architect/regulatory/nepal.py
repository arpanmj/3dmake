"""Nepal-specific regulatory rules (NBC, KTM building bylaws)."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
from uuid import uuid4

from .rules import RegulatoryRule, RuleCategory, RuleSeverity, ApplicabilityType, RuleSet


class NepalJurisdiction(str, Enum):
    """Nepal jurisdiction codes."""
    NATIONAL = "NP"           # National Building Code
    KTM = "NP-KTM"            # Kathmandu Metropolitan City
    LALITPUR = "NP-LAL"       # Lalitpur Metropolitan City
    BHAKTAPUR = "NP-BKT"      # Bhaktapur Municipality
    POKHARA = "NP-POK"        # Pokhara Metropolitan City
    BHARATPUR = "NP-BHR"      # Bharatpur Metropolitan City


@dataclass
class NepalBuildingCode:
    """Nepal National Building Code (NBC) parameters."""
    # NBC 105: Seismic Design
    seismic_zone: str = "Zone IV"  # Kathmandu is Zone IV
    importance_factor: float = 1.0
    response_reduction_factor: float = 5.0
    
    # NBC 106: Concrete Design
    concrete_grade_min: str = "M20"
    steel_grade_min: str = "Fe415"
    
    # NBC 107: Steel Design
    steel_yield_stress: int = 250  # MPa
    
    # NBC 108: Timber Design
    timber_stress_grade: str = "SG1"
    
    # NBC 109: Masonry Design
    masonry_mortar_grade: str = "M1"


def create_national_building_code_ruleset() -> RuleSet:
    """Create Nepal National Building Code rule set."""
    ruleset = RuleSet(
        name="Nepal National Building Code (NBC)",
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        version="2020",
        effective_date="2020-01-01",
        description="Nepal National Building Code 2020 (NBC 101-112)",
    )
    
    # NBC 101: General Requirements
    ruleset.add_rule(RegulatoryRule(
        code="NBC-101-4.1",
        name="Building Classification",
        description="Buildings shall be classified by occupancy and height",
        category=RuleCategory.BUILDING_CODE,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 101",
        section_reference="4.1",
        parameters={"occupancy_types": ["residential", "commercial", "industrial", "institutional"]},
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="NBC-101-5.2",
        name="Minimum Plot Size",
        description="Minimum plot size for residential buildings",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 101",
        section_reference="5.2",
        parameters={"min_plot_area_sqm": 60, "min_frontage_m": 6},
    ))
    
    # NBC 103: Lighting and Ventilation
    ruleset.add_rule(RegulatoryRule(
        code="NBC-103-4.1",
        name="Natural Lighting",
        description="Habitable rooms shall have window area >= 1/10 of floor area",
        category=RuleCategory.BUILDING_CODE,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 103",
        section_reference="4.1",
        parameters={"window_to_floor_ratio": 0.1},
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="NBC-103-4.2",
        name="Natural Ventilation",
        description="Habitable rooms shall have openable window area >= 1/20 of floor area",
        category=RuleCategory.BUILDING_CODE,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 103",
        section_reference="4.2",
        parameters={"openable_window_to_floor_ratio": 0.05},
    ))
    
    # NBC 104: Staircase and Exit Requirements
    ruleset.add_rule(RegulatoryRule(
        code="NBC-104-4.1",
        name="Staircase Width",
        description="Minimum staircase width for residential buildings",
        category=RuleCategory.FIRE_SAFETY,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 104",
        section_reference="4.1",
        parameters={"min_stair_width_mm": 900},
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="NBC-104-4.2",
        name="Tread and Riser Dimensions",
        description="Stair tread and riser dimensions",
        category=RuleCategory.BUILDING_CODE,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 104",
        section_reference="4.2",
        parameters={"min_tread_mm": 250, "max_riser_mm": 190},
    ))
    
    # NBC 105: Seismic Design
    ruleset.add_rule(RegulatoryRule(
        code="NBC-105-5.1",
        name="Seismic Zone Factor",
        description="Seismic zone factor for Kathmandu (Zone IV)",
        category=RuleCategory.STRUCTURAL,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 105",
        section_reference="5.1",
        parameters={"zone_factor": 0.24, "seismic_zone": "IV"},
        requires_professional_review=True,
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="NBC-105-6.2",
        name="Importance Factor",
        description="Importance factor for different occupancy categories",
        category=RuleCategory.STRUCTURAL,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 105",
        section_reference="6.2",
        parameters={"importance_factors": {"residential": 1.0, "commercial": 1.2, "essential": 1.5}},
        requires_professional_review=True,
    ))
    
    # NBC 106: Concrete Design
    ruleset.add_rule(RegulatoryRule(
        code="NBC-106-5.1",
        name="Minimum Concrete Grade",
        description="Minimum concrete grade for structural elements",
        category=RuleCategory.STRUCTURAL,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 106",
        section_reference="5.1",
        parameters={"min_grade": "M20"},
        requires_professional_review=True,
    ))
    
    # NBC 109: Masonry Design
    ruleset.add_rule(RegulatoryRule(
        code="NBC-109-4.1",
        name="Masonry Wall Thickness",
        description="Minimum thickness of load-bearing masonry walls",
        category=RuleCategory.STRUCTURAL,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 109",
        section_reference="4.1",
        parameters={"min_thickness_mm": 230},
        requires_professional_review=True,
    ))
    
    # NBC 111: Plumbing
    ruleset.add_rule(RegulatoryRule(
        code="NBC-111-4.1",
        name="Water Supply",
        description="Minimum water supply requirements",
        category=RuleCategory.PLUMBING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 111",
        section_reference="4.1",
        parameters={"min_water_supply_lpd": 135},  # liters per day per person
    ))
    
    # NBC 112: Electrical
    ruleset.add_rule(RegulatoryRule(
        code="NBC-112-4.1",
        name="Electrical Load Calculation",
        description="Minimum electrical load for residential units",
        category=RuleCategory.ELECTRICAL,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.NATIONAL.value,
        source_document="NBC 112",
        section_reference="4.1",
        parameters={"min_load_per_sqm_va": 30},
    ))
    
    return ruleset


def create_ktm_bylaws_ruleset() -> RuleSet:
    """Create Kathmandu Metropolitan City building bylaws rule set."""
    ruleset = RuleSet(
        name="Kathmandu Metropolitan City Building Bylaws",
        jurisdiction=NepalJurisdiction.KTM.value,
        version="2018",
        effective_date="2018-01-01",
        description="KTM Building Bylaws 2018",
    )
    
    # Ground coverage
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-12.1",
        name="Ground Coverage",
        description="Maximum ground coverage for residential plots",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="12.1",
        parameters={
            "max_coverage_percent": {"ro-1": 60, "ro-2": 50, "ro-3": 40},
        },
    ))
    
    # Floor Area Ratio (FAR)
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-12.2",
        name="Floor Area Ratio",
        description="Maximum FAR by zone",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="12.2",
        parameters={
            "max_far": {"ro-1": 2.5, "ro-2": 2.0, "ro-3": 1.5, "commercial": 3.0},
        },
    ))
    
    # Building height
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-13.1",
        name="Building Height Limit",
        description="Maximum building height by zone",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="13.1",
        parameters={
            "max_height_m": {"ro-1": 16, "ro-2": 13, "ro-3": 10, "commercial": 24},
        },
    ))
    
    # Setbacks
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-14.1",
        name="Front Setback",
        description="Minimum front setback by road width",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="14.1",
        parameters={
            "front_setback_m": {">=12": 4.5, "9-12": 3.0, "6-9": 2.0, "<6": 1.5},
        },
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-14.2",
        name="Side and Rear Setbacks",
        description="Minimum side and rear setbacks",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="14.2",
        parameters={
            "side_setback_m": 1.5,
            "rear_setback_m": 2.0,
        },
    ))
    
    # Parking
    ruleset.add_rule(RegulatoryRule(
        code="KTM-BL-15.1",
        name="Parking Requirements",
        description="Minimum parking spaces",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.KTM.value,
        source_document="KTM Building Bylaws",
        section_reference="15.1",
        parameters={
            "parking_per_unit": {"residential": 0.5, "commercial": 1.0},
        },
    ))
    
    return ruleset


def create_lalitpur_bylaws_ruleset() -> RuleSet:
    """Create Lalitpur Metropolitan City building bylaws rule set."""
    ruleset = RuleSet(
        name="Lalitpur Metropolitan City Building Bylaws",
        jurisdiction=NepalJurisdiction.LALITPUR.value,
        version="2019",
        effective_date="2019-01-01",
        description="Lalitpur Building Bylaws 2019",
    )
    
    # Similar structure to KTM but with Lalitpur-specific values
    ruleset.add_rule(RegulatoryRule(
        code="LAL-BL-12.1",
        name="Ground Coverage",
        description="Maximum ground coverage for residential plots in Lalitpur",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.LALITPUR.value,
        source_document="Lalitpur Building Bylaws",
        section_reference="12.1",
        parameters={
            "max_coverage_percent": {"ro-1": 55, "ro-2": 45, "ro-3": 35},
        },
    ))
    
    ruleset.add_rule(RegulatoryRule(
        code="LAL-BL-12.2",
        name="Floor Area Ratio",
        description="Maximum FAR by zone in Lalitpur",
        category=RuleCategory.ZONING,
        severity=RuleSeverity.MANDATORY,
        jurisdiction=NepalJurisdiction.LALITPUR.value,
        source_document="Lalitpur Building Bylaws",
        section_reference="12.2",
        parameters={
            "max_far": {"ro-1": 2.2, "ro-2": 1.8, "ro-3": 1.3, "commercial": 2.8},
        },
    ))
    
    return ruleset


def get_nepal_rulesets() -> list[RuleSet]:
    """Get all Nepal regulatory rule sets."""
    return [
        create_national_building_code_ruleset(),
        create_ktm_bylaws_ruleset(),
        create_lalitpur_bylaws_ruleset(),
    ]


def register_nepal_rules(registry: Any) -> None:
    """Register Nepal rules in registry."""
    for ruleset in get_nepal_rulesets():
        registry.register(ruleset)