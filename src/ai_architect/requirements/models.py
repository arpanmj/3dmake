"""Requirement entity models and data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field
from uuid import uuid4

from ..config.constants import (
    RequirementClassification,
    RequirementType,
    ValidationStatus,
)
from ..core.entities import RequirementEntity, generate_id, now_iso


# =============================================================================
# Requirement Parameter Schemas
# =============================================================================

@dataclass
class PlotRequirementParams:
    """Parameters for plot requirements."""
    min_area_mm2: float | None = None
    max_area_mm2: float | None = None
    min_frontage_mm: float | None = None
    max_depth_mm: float | None = None
    orientation_preference: str | None = None  # north, south, east, west
    setback_front_mm: float | None = None
    setback_rear_mm: float | None = None
    setback_side_mm: float | None = None
    max_coverage_ratio: float | None = None
    max_far: float | None = None  # Floor Area Ratio
    height_limit_mm: float | None = None
    topography: str | None = None  # flat, sloped, irregular
    access_points: list[str] = field(default_factory=list)  # road names/IDs


@dataclass
class BuildingRequirementParams:
    """Parameters for building requirements."""
    min_floors: int = 1
    max_floors: int = 1
    min_total_area_mm2: float | None = None
    max_total_area_mm2: float | None = None
    building_type: str | None = None  # residential, commercial, mixed
    style: str | None = None
    structure_type: str | None = None  # concrete, steel, timber, masonry


@dataclass
class FloorRequirementParams:
    """Parameters for floor requirements."""
    level: int = 0  # 0 = ground
    min_area_mm2: float | None = None
    max_area_mm2: float | None = None
    min_ceiling_height_mm: float = 2400
    max_ceiling_height_mm: float = 4000
    floor_type: str | None = None  # living, parking, mechanical, roof


@dataclass
class RoomRequirementParams:
    """Parameters for room requirements."""
    room_type: str = "generic"  # bedroom, kitchen, bathroom, living, office, etc.
    min_area_mm2: float | None = None
    max_area_mm2: float | None = None
    min_width_mm: float | None = None
    min_height_mm: float | None = None
    min_aspect_ratio: float | None = None  # width/height
    max_aspect_ratio: float | None = None
    required_orientation: int | None = None  # 0, 90, 180, 270
    required_adjacencies: list[str] = field(default_factory=list)  # room_type names
    preferred_adjacencies: list[str] = field(default_factory=list)
    prohibited_adjacencies: list[str] = field(default_factory=list)
    requires_external_access: bool = False
    requires_external_window: bool = False
    min_window_area_mm2: float | None = None
    is_circulation: bool = False
    finishes: dict[str, str] = field(default_factory=dict)  # floor, wall, ceiling


@dataclass
class DimensionRequirementParams:
    """Parameters for dimension requirements."""
    target_mm: float
    tolerance_mm: float = 50
    dimension_type: str = "exact"  # exact, minimum, maximum, range
    applies_to: str = "room"  # room, wall, opening, building, floor


@dataclass
class OrientationRequirementParams:
    """Parameters for orientation requirements."""
    target_orientation: int  # 0, 90, 180, 270
    tolerance_degrees: int = 0
    applies_to: str = "building"  # building, floor, room, wall
    priority: str = "preferred"  # mandatory, preferred


@dataclass
class AccessRequirementParams:
    """Parameters for access requirements."""
    from_type: str  # external, room, corridor, stair
    to_type: str  # room, corridor, stair, external
    from_id: str | None = None
    to_id: str | None = None
    access_type: str = "door"  # door, window, opening, stair, elevator
    min_width_mm: float = 900
    accessible: bool = True
    fire_rated: bool = False


@dataclass
class CirculationRequirementParams:
    """Parameters for circulation requirements."""
    connects: list[str] = field(default_factory=list)  # room IDs or types
    min_width_mm: float = 1200
    max_travel_distance_mm: float | None = None
    requires_natural_light: bool = False
    accessible: bool = True


@dataclass
class BudgetRequirementParams:
    """Parameters for budget requirements."""
    min_budget: float | None = None
    max_budget: float | None = None
    currency: str = "USD"
    cost_per_mm2: float | None = None
    contingency_percent: float = 10.0


@dataclass
class StyleRequirementParams:
    """Parameters for architectural style requirements."""
    style_name: str
    style_parameters: dict[str, Any] = field(default_factory=dict)
    strictness: str = "preferred"  # mandatory, preferred, inspirational


@dataclass
class JurisdictionRequirementParams:
    """Parameters for regulatory jurisdiction requirements."""
    jurisdiction_code: str  # e.g., "NP-KTM" for Kathmandu, Nepal
    regulation_set: str = "building_code"
    applicable_sections: list[str] = field(default_factory=list)
    overrides: dict[str, Any] = field(default_factory=dict)


# =============================================================================
# Requirement Factory
# =============================================================================

class RequirementFactory:
    """Factory for creating requirement entities."""
    
    @staticmethod
    def create_plot_requirement(project_id: str, params: PlotRequirementParams,
                                classification: RequirementClassification = RequirementClassification.MANDATORY,
                                source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,  # Will be updated when revision is created
            requirement_type=RequirementType.PLOT,
            classification=classification,
            description=f"Plot requirements: {params.__dict__}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_building_requirement(project_id: str, params: BuildingRequirementParams,
                                    classification: RequirementClassification = RequirementClassification.MANDATORY,
                                    source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.BUILDING,
            classification=classification,
            description=f"Building requirements: {params.__dict__}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_floor_requirement(project_id: str, params: FloorRequirementParams,
                                 classification: RequirementClassification = RequirementClassification.MANDATORY,
                                 source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.FLOOR,
            classification=classification,
            description=f"Floor requirements: {params.__dict__}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_room_requirement(project_id: str, params: RoomRequirementParams,
                                classification: RequirementClassification = RequirementClassification.MANDATORY,
                                source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.ROOM,
            classification=classification,
            description=f"Room requirements ({params.room_type}): {params.__dict__}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_dimension_requirement(project_id: str, params: DimensionRequirementParams,
                                     classification: RequirementClassification = RequirementClassification.MANDATORY,
                                     source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.DIMENSION,
            classification=classification,
            description=f"Dimension requirement: {params.target_mm}mm ±{params.tolerance_mm}mm",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_orientation_requirement(project_id: str, params: OrientationRequirementParams,
                                       classification: RequirementClassification = RequirementClassification.PREFERRED,
                                       source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.ORIENTATION,
            classification=classification,
            description=f"Orientation requirement: {params.target_orientation}°",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_access_requirement(project_id: str, params: AccessRequirementParams,
                                  classification: RequirementClassification = RequirementClassification.MANDATORY,
                                  source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.ACCESS,
            classification=classification,
            description=f"Access requirement: {params.from_type} -> {params.to_type}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_circulation_requirement(project_id: str, params: CirculationRequirementParams,
                                       classification: RequirementClassification = RequirementClassification.MANDATORY,
                                       source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.CIRCULATION,
            classification=classification,
            description=f"Circulation requirement connecting: {params.connects}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_budget_requirement(project_id: str, params: BudgetRequirementParams,
                                  classification: RequirementClassification = RequirementClassification.PREFERRED,
                                  source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.BUDGET,
            classification=classification,
            description=f"Budget requirement: {params.min_budget}-{params.max_budget} {params.currency}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_style_requirement(project_id: str, params: StyleRequirementParams,
                                 classification: RequirementClassification = RequirementClassification.PREFERRED,
                                 source: str = "user") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.STYLE,
            classification=classification,
            description=f"Style requirement: {params.style_name}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )
    
    @staticmethod
    def create_jurisdiction_requirement(project_id: str, params: JurisdictionRequirementParams,
                                        classification: RequirementClassification = RequirementClassification.MANDATORY,
                                        source: str = "regulatory") -> RequirementEntity:
        return RequirementEntity(
            id=generate_id(),
            entity_type="requirement",
            revision_id=project_id,
            requirement_type=RequirementType.JURISDICTION,
            classification=classification,
            description=f"Jurisdiction requirement: {params.jurisdiction_code}",
            parameters=params.__dict__,
            source=source,
            confidence=1.0,
        )


# =============================================================================
# Requirement Set
# =============================================================================

@dataclass
class RequirementSet:
    """Complete set of requirements for a project."""
    plot: PlotRequirementParams | None = None
    building: BuildingRequirementParams | None = None
    floors: list[FloorRequirementParams] = field(default_factory=list)
    rooms: list[RoomRequirementParams] = field(default_factory=list)
    dimensions: list[DimensionRequirementParams] = field(default_factory=list)
    orientations: list[OrientationRequirementParams] = field(default_factory=list)
    access: list[AccessRequirementParams] = field(default_factory=list)
    circulation: list[CirculationRequirementParams] = field(default_factory=list)
    budget: BudgetRequirementParams | None = None
    style: StyleRequirementParams | None = None
    jurisdiction: JurisdictionRequirementParams | None = None
    
    def to_entities(self, project_id: str) -> list[RequirementEntity]:
        """Convert to list of RequirementEntity objects."""
        entities = []
        factory = RequirementFactory()
        
        if self.plot:
            entities.append(factory.create_plot_requirement(project_id, self.plot))
        if self.building:
            entities.append(factory.create_building_requirement(project_id, self.building))
        for floor in self.floors:
            entities.append(factory.create_floor_requirement(project_id, floor))
        for room in self.rooms:
            entities.append(factory.create_room_requirement(project_id, room))
        for dim in self.dimensions:
            entities.append(factory.create_dimension_requirement(project_id, dim))
        for orient in self.orientations:
            entities.append(factory.create_orientation_requirement(project_id, orient))
        for access in self.access:
            entities.append(factory.create_access_requirement(project_id, access))
        for circ in self.circulation:
            entities.append(factory.create_circulation_requirement(project_id, circ))
        if self.budget:
            entities.append(factory.create_budget_requirement(project_id, self.budget))
        if self.style:
            entities.append(factory.create_style_requirement(project_id, self.style))
        if self.jurisdiction:
            entities.append(factory.create_jurisdiction_requirement(project_id, self.jurisdiction))
        
        return entities
    
    @classmethod
    def from_entities(cls, entities: list[RequirementEntity]) -> "RequirementSet":
        """Create RequirementSet from entities."""
        req_set = cls()
        for entity in entities:
            params = entity.parameters
            if entity.requirement_type == RequirementType.PLOT:
                req_set.plot = PlotRequirementParams(**params)
            elif entity.requirement_type == RequirementType.BUILDING:
                req_set.building = BuildingRequirementParams(**params)
            elif entity.requirement_type == RequirementType.FLOOR:
                req_set.floors.append(FloorRequirementParams(**params))
            elif entity.requirement_type == RequirementType.ROOM:
                req_set.rooms.append(RoomRequirementParams(**params))
            elif entity.requirement_type == RequirementType.DIMENSION:
                req_set.dimensions.append(DimensionRequirementParams(**params))
            elif entity.requirement_type == RequirementType.ORIENTATION:
                req_set.orientations.append(OrientationRequirementParams(**params))
            elif entity.requirement_type == RequirementType.ACCESS:
                req_set.access.append(AccessRequirementParams(**params))
            elif entity.requirement_type == RequirementType.CIRCULATION:
                req_set.circulation.append(CirculationRequirementParams(**params))
            elif entity.requirement_type == RequirementType.BUDGET:
                req_set.budget = BudgetRequirementParams(**params)
            elif entity.requirement_type == RequirementType.STYLE:
                req_set.style = StyleRequirementParams(**params)
            elif entity.requirement_type == RequirementType.JURISDICTION:
                req_set.jurisdiction = JurisdictionRequirementParams(**params)
        
        return req_set