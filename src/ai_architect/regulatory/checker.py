"""Regulatory rule applicability and validation checker."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from datetime import datetime

from ..core.entities import CAS
from .rules import RuleRegistry, RegulatoryRule, RuleCategory, RuleSeverity, ApplicabilityType
from .nepal import get_nepal_rulesets, NepalJurisdiction


@dataclass
class RuleCheckResult:
    """Result of checking a single rule."""
    rule_id: str
    rule_code: str
    rule_name: str
    category: RuleCategory
    severity: RuleSeverity
    passed: bool
    messages: list[str]
    evidence: dict[str, Any] = field(default_factory=dict)
    requires_professional_review: bool = False


@dataclass
class ComplianceReport:
    """Complete compliance report."""
    report_id: str
    revision_id: str
    jurisdiction: str
    checked_at: str
    results: list[RuleCheckResult] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)
    
    def add_result(self, result: RuleCheckResult) -> None:
        self.results.append(result)
        self._update_summary()
    
    def _update_summary(self) -> None:
        self.summary = {}
        for result in self.results:
            key = f"{result.severity.value}_{'pass' if result.passed else 'fail'}"
            self.summary[key] = self.summary.get(key, 0) + 1
    
    def get_failed_mandatory(self) -> list[RuleCheckResult]:
        return [r for r in self.results if r.severity == RuleSeverity.MANDATORY and not r.passed]
    
    def get_professional_review_required(self) -> list[RuleCheckResult]:
        return [r for r in self.results if r.requires_professional_review]
    
    def is_compliant(self) -> bool:
        return all(r.passed or r.severity != RuleSeverity.MANDATORY for r in self.results)


class RegulatoryChecker:
    """Checks CAS against regulatory rules."""
    
    def __init__(self, rule_registry: RuleRegistry | None = None):
        self.rule_registry = rule_registry or RuleRegistry()
        # Register default Nepal rules
        for ruleset in get_nepal_rulesets():
            self.rule_registry.register(ruleset)
    
    def check_compliance(self, cas: CAS, jurisdiction: str = NepalJurisdiction.NATIONAL.value,
                         context: dict[str, Any] | None = None) -> ComplianceReport:
        """Check CAS compliance with regulations."""
        context = context or {}
        context.update({
            "jurisdiction": jurisdiction,
            "building_type": context.get("building_type", "residential"),
            "project_type": context.get("project_type", "new_construction"),
            "num_floors": len(cas.floors),
            "total_area_sqm": self._calculate_total_area(cas),
            "plot_area_sqm": context.get("plot_area_sqm", 0),
            "road_width_m": context.get("road_width_m", 6),
            "zone": context.get("zone", "ro-1"),
        })
        
        report = ComplianceReport(
            report_id=f"compliance_{cas.project.id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
            revision_id=getattr(cas, 'revision_id', ''),
            jurisdiction=jurisdiction,
            checked_at=datetime.utcnow().isoformat() + "Z",
        )
        
        # Get applicable rulesets
        rulesets = self.rule_registry.get_by_jurisdiction(jurisdiction)
        if not rulesets:
            # Fall back to national
            rulesets = self.rule_registry.get_by_jurisdiction(NepalJurisdiction.NATIONAL.value)
        
        for ruleset in rulesets:
            for rule in ruleset.rules:
                if not rule.is_applicable(context):
                    continue
                
                result = self._check_rule(cas, rule, context)
                report.add_result(result)
        
        return report
    
    def _check_rule(self, cas: CAS, rule: RegulatoryRule, context: dict) -> RuleCheckResult:
        """Check a single rule."""
        passed = True
        messages = []
        evidence = {}
        
        # Dispatch to specific check methods
        if rule.code.startswith("NBC-103"):
            passed, messages, evidence = self._check_nbc103(cas, rule, context)
        elif rule.code.startswith("NBC-104"):
            passed, messages, evidence = self._check_nbc104(cas, rule, context)
        elif rule.code.startswith("KTM-BL-12"):
            passed, messages, evidence = self._check_ktm_zoning(cas, rule, context)
        elif rule.code.startswith("KTM-BL-13"):
            passed, messages, evidence = self._check_ktm_height(cas, rule, context)
        elif rule.code.startswith("KTM-BL-14"):
            passed, messages, evidence = self._check_ktm_setbacks(cas, rule, context)
        elif rule.code.startswith("KTM-BL-15"):
            passed, messages, evidence = self._check_ktm_parking(cas, rule, context)
        else:
            passed, messages = True, ["Rule check not implemented"]
        
        return RuleCheckResult(
            rule_id=rule.rule_id,
            rule_code=rule.code,
            rule_name=rule.name,
            category=rule.category,
            severity=rule.severity,
            passed=passed,
            messages=messages,
            evidence=evidence,
            requires_professional_review=rule.requires_professional_review,
        )
    
    def _calculate_total_area(self, cas: CAS) -> float:
        """Calculate total floor area in sqm."""
        total = 0.0
        for room in cas.rooms:
            area = room.geometry.width * room.geometry.height * 0.25 / 1_000_000
            total += area
        return total
    
    # =========================================================================
    # NBC 103: Lighting and Ventilation
    # =========================================================================
    
    def _check_nbc103(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        if rule.code == "NBC-103-4.1":  # Natural lighting
            ratio = rule.parameters.get("window_to_floor_ratio", 0.1)
            errors = []
            evidence = {"ratio_required": ratio}
            
            for room in cas.rooms:
                if room.room_type in ["living", "bedroom", "kitchen", "dining"]:
                    floor_area = room.geometry.width * room.geometry.height * 0.25
                    # Would need window data - simplified
                    window_area = self._estimate_window_area(room, cas)
                    
                    if window_area < floor_area * ratio:
                        errors.append(f"Room {room.id}: window area {window_area:.1f} < required {floor_area * ratio:.1f}")
            
            return len(errors) == 0, errors, evidence
        
        elif rule.code == "NBC-103-4.2":  # Natural ventilation
            ratio = rule.parameters.get("openable_window_to_floor_ratio", 0.05)
            errors = []
            evidence = {"ratio_required": ratio}
            
            for room in cas.rooms:
                if room.room_type in ["living", "bedroom", "kitchen", "dining"]:
                    floor_area = room.geometry.width * room.geometry.height * 0.25
                    openable_area = self._estimate_openable_window_area(room, cas)
                    
                    if openable_area < floor_area * ratio:
                        errors.append(f"Room {room.id}: openable window area {openable_area:.1f} < required {floor_area * ratio:.1f}")
            
            return len(errors) == 0, errors, evidence
        
        return True, ["Not implemented"], {}
    
    # =========================================================================
    # NBC 104: Staircase
    # =========================================================================
    
    def _check_nbc104(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        if rule.code == "NBC-104-4.1":  # Staircase width
            min_width = rule.parameters.get("min_stair_width_mm", 900)
            errors = []
            
            for space in cas.spaces:
                if space.space_type == "stair":
                    width = space.geometry.width * 0.5
                    if width < min_width:
                        errors.append(f"Stair {space.id}: width {width:.0f}mm < {min_width}mm")
            
            return len(errors) == 0, errors, {"min_width_mm": min_width}
        
        elif rule.code == "NBC-104-4.2":  # Tread and riser
            min_tread = rule.parameters.get("min_tread_mm", 250)
            max_riser = rule.parameters.get("max_riser_mm", 190)
            errors = []
            
            # Would need detailed stair geometry
            return True, ["Stair tread/riser check not implemented"], {
                "min_tread_mm": min_tread,
                "max_riser_mm": max_riser,
            }
        
        return True, ["Not implemented"], {}
    
    # =========================================================================
    # KTM Zoning
    # =========================================================================
    
    def _check_ktm_zoning(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        zone = context.get("zone", "ro-1")
        
        if rule.code == "KTM-BL-12.1":  # Ground coverage
            max_cov = rule.parameters.get("max_coverage_percent", {}).get(zone, 50)
            plot_area = context.get("plot_area_sqm", 0)
            
            if plot_area > 0:
                building = cas.buildings[0] if cas.buildings else None
                if building:
                    footprint_area = building.footprint.width * building.footprint.height * 0.25 / 1_000_000
                    coverage = (footprint_area / plot_area) * 100
                    
                    if coverage > max_cov:
                        return False, [
                            f"Ground coverage {coverage:.1f}% > max {max_cov}% for zone {zone}"
                        ], {"coverage_percent": coverage, "max_percent": max_cov}
                    
                    return True, [f"Ground coverage {coverage:.1f}% OK"], {"coverage_percent": coverage}
            
            return True, ["Plot area not specified"], {}
        
        elif rule.code == "KTM-BL-12.2":  # FAR
            max_far = rule.parameters.get("max_far", {}).get(zone, 2.0)
            plot_area = context.get("plot_area_sqm", 0)
            
            if plot_area > 0:
                total_floor_area = self._calculate_total_area(cas)
                far = total_floor_area / plot_area
                
                if far > max_far:
                    return False, [
                        f"FAR {far:.2f} > max {max_far} for zone {zone}"
                    ], {"far": far, "max_far": max_far}
                
                return True, [f"FAR {far:.2f} OK"], {"far": far}
            
            return True, ["Plot area not specified"], {}
        
        return True, ["Not implemented"], {}
    
    def _check_ktm_height(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        zone = context.get("zone", "ro-1")
        max_heights = rule.parameters.get("max_height_m", {})
        max_height = max_heights.get(zone, 16)
        
        building = cas.buildings[0] if cas.buildings else None
        if building:
            total_height = building.num_floors * (building.height_per_floor_mm / 1000)
            if total_height > max_height:
                return False, [
                    f"Building height {total_height:.1f}m > max {max_height}m for zone {zone}"
                ], {"height_m": total_height, "max_height_m": max_height}
            
            return True, [f"Building height {total_height:.1f}m OK"], {"height_m": total_height}
        
        return True, ["No building found"], {}
    
    def _check_ktm_setbacks(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        if rule.code == "KTM-BL-14.1":  # Front setback
            road_width = context.get("road_width_m", 6)
            setbacks = rule.parameters.get("front_setback_m", {})
            
            # Find applicable setback
            required = 1.5
            for rw, sb in sorted(setbacks.items()):
                if rw == ">12" and road_width >= 12:
                    required = sb
                elif "-" in rw:
                    min_w, max_w = map(float, rw.split("-"))
                    if min_w <= road_width <= max_w:
                        required = sb
                elif rw.startswith("<"):
                    max_w = float(rw[1:])
                    if road_width < max_w:
                        required = sb
            
            building = cas.buildings[0] if cas.buildings else None
            if building:
                # Simplified - would need actual setback measurement
                return True, [f"Front setback check: required {required}m"], {"required_m": required}
            
            return True, ["No building"], {}
        
        elif rule.code == "KTM-BL-14.2":  # Side/rear setbacks
            side = rule.parameters.get("side_setback_m", 1.5)
            rear = rule.parameters.get("rear_setback_m", 2.0)
            
            return True, [f"Side setback: {side}m, Rear setback: {rear}m"], {
                "side_setback_m": side,
                "rear_setback_m": rear,
            }
    
    def _check_ktm_parking(self, cas: CAS, rule: RegulatoryRule, context: dict) -> tuple[bool, list[str], dict]:
        parking_req = rule.parameters.get("parking_per_unit", {})
        residential = parking_req.get("residential", 0.5)
        
        # Count residential units
        units = sum(1 for r in cas.rooms if r.room_type in ["bedroom", "living"])
        required = units * residential
        
        return True, [f"Required parking: {required:.1f} spaces for {units} units"], {
            "required_spaces": required,
            "units": units,
        }
    
    def _estimate_window_area(self, room: Any, cas: CAS) -> float:
        """Estimate window area for room (simplified)."""
        # Would need to check openings in room walls
        return 0.0
    
    def _estimate_openable_window_area(self, room: Any, cas: CAS) -> float:
        """Estimate openable window area for room."""
        return 0.0


def create_regulatory_checker() -> RegulatoryChecker:
    return RegulatoryChecker()