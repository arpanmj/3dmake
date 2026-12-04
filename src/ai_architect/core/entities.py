"""Core entity definitions for CAS (Canonical Architectural Specification)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator
from typing_extensions import Annotated

from ..config.constants import (
    EntityType,
    RequirementClassification,
    RequirementType,
    ValidationStatus,
    RevisionStatus,
    WallJunctionType,
    OpeningType,
    MAX_COORDINATE_UNITS,
    MIN_COORDINATE_UNITS,
    SUPPORTED_ORIENTATIONS,
    PRECISION_UNIT_MM,
)


# =============================================================================
# Base Types & Utilities
# =============================================================================

def generate_id() -> str:
    """Generate a stable UUID4 string."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Current UTC time in ISO format."""
    return datetime.utcnow().isoformat() + "Z"


Coordinate = Annotated[int, Field(ge=MIN_COORDINATE_UNITS, le=MAX_COORDINATE_UNITS)]
Dimension = Annotated[int, Field(gt=0, le=MAX_COORDINATE_UNITS)]
Orientation = Annotated[int, Field(ge=0, le=270)]


def validate_orientation(v: int) -> int:
    """Validate orientation is supported (0, 90, 180, 270)."""
    if v not in SUPPORTED_ORIENTATIONS:
        raise ValueError(f"Orientation must be one of {SUPPORTED_ORIENTATIONS}, got {v}")
    return v


# =============================================================================
# Geometry Primitives
# =============================================================================

class Point2D(BaseModel):
    """2D point in precision units."""
    x: Coordinate
    y: Coordinate
    
    def to_mm(self) -> tuple[float, float]:
        return (self.x * PRECISION_UNIT_MM, self.y * PRECISION_UNIT_MM)
    
    @classmethod
    def from_mm(cls, x_mm: float, y_mm: float) -> Point2D:
        return cls(x=int(round(x_mm * 2)), y=int(round(y_mm * 2)))


class Rectangle2D(BaseModel):
    """Axis-aligned rectangle in precision units."""
    x: Coordinate
    y: Coordinate
    width: Dimension
    height: Dimension
    orientation: Orientation = 0
    
    @field_validator("orientation")
    @classmethod
    def _validate_orientation(cls, v: int) -> int:
        return validate_orientation(v)
    
    @property
    def x2(self) -> int:
        return self.x + self.width
    
    @property
    def y2(self) -> int:
        return self.y + self.height
    
    def to_mm(self) -> tuple[float, float, float, float]:
        return (self.x * PRECISION_UNIT_MM, self.y * PRECISION_UNIT_MM,
                self.width * PRECISION_UNIT_MM, self.height * PRECISION_UNIT_MM)
    
    def contains(self, other: Rectangle2D) -> bool:
        return (self.x <= other.x and self.y <= other.y and
                self.x2 >= other.x2 and self.y2 >= other.y2)
    
    def intersects(self, other: Rectangle2D) -> bool:
        return not (self.x2 <= other.x or other.x2 <= self.x or
                    self.y2 <= other.y or other.y2 <= self.y)


class Polygon2D(BaseModel):
    """2D polygon as list of points (counter-clockwise)."""
    points: list[Point2D] = Field(min_length=3)
    
    def is_valid(self) -> bool:
        """Basic validity check."""
        if len(self.points) < 3:
            return False
        # Check no duplicate consecutive points
        for i in range(len(self.points)):
            p1 = self.points[i]
            p2 = self.points[(i + 1) % len(self.points)]
            if p1.x == p2.x and p1.y == p2.y:
                return False
        return True


# =============================================================================
# CAS Entities
# =============================================================================

class BaseEntity(BaseModel):
    """Base class for all CAS entities."""
    id: str = Field(default_factory=generate_id)
    entity_type: EntityType
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)
    revision_id: str  # Reference to owning revision
    
    model_config = {"extra": "forbid"}


class ProjectEntity(BaseEntity):
    """Project root entity."""
    entity_type: Literal[EntityType.PROJECT] = EntityType.PROJECT
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    schema_version: int = 1
    metadata: dict[str, Any] = Field(default_factory=dict)


class BuildingEntity(BaseEntity):
    """Building entity."""
    entity_type: Literal[EntityType.BUILDING] = EntityType.BUILDING
    project_id: str
    name: str = Field(min_length=1, max_length=255)
    footprint: Rectangle2D
    num_floors: int = Field(default=1, ge=1, le=10)
    height_per_floor_mm: int = Field(default=3000, ge=2000, le=5000)
    style: str = ""
    jurisdiction: str = ""
    budget_min: Optional[float] = None
    budget_max: Optional[float] = None


class FloorEntity(BaseEntity):
    """Floor entity."""
    entity_type: Literal[EntityType.FLOOR] = EntityType.FLOOR
    building_id: str
    level: int = Field(ge=0, le=10)  # 0 = ground floor
    name: str = ""
    height_mm: int = Field(default=3000, ge=2000, le=5000)
    footprint: Rectangle2D  # Can differ from building for setbacks


class RoomEntity(BaseEntity):
    """Room/space entity."""
    entity_type: Literal[EntityType.ROOM] = EntityType.ROOM
    floor_id: str
    name: str = Field(min_length=1, max_length=255)
    room_type: str = "generic"  # bedroom, kitchen, bathroom, etc.
    geometry: Rectangle2D
    min_area_mm2: Optional[int] = None
    max_area_mm2: Optional[int] = None
    min_width_mm: Optional[int] = None
    min_height_mm: Optional[int] = None
    required_adjacencies: list[str] = Field(default_factory=list)  # Room IDs
    preferred_adjacencies: list[str] = Field(default_factory=list)
    prohibited_adjacencies: list[str] = Field(default_factory=list)
    required_orientation: Optional[Orientation] = None
    is_circulation: bool = False
    is_external_access: bool = False
    finishes: dict[str, str] = Field(default_factory=dict)  # floor, wall, ceiling materials


class SpaceEntity(BaseEntity):
    """Circulation/access space entity (corridors, lobbies, stairs)."""
    entity_type: Literal[EntityType.SPACE] = EntityType.SPACE
    floor_id: str
    name: str = Field(min_length=1, max_length=255)
    space_type: str = "corridor"  # corridor, lobby, stair, elevator, shaft
    geometry: Rectangle2D
    connects_rooms: list[str] = Field(default_factory=list)  # Room IDs
    is_vertical_circulation: bool = False


class WallEntity(BaseEntity):
    """Wall entity."""
    entity_type: Literal[EntityType.WALL] = EntityType.WALL
    floor_id: str
    wall_type: str = "internal"  # internal, external, party, shear
    start: Point2D
    end: Point2D
    thickness_mm: int = Field(default=200, ge=50, le=500)
    height_mm: int = Field(default=3000, ge=2000, le=5000)
    material: str = "concrete"
    finish_left: str = ""
    finish_right: str = ""
    is_load_bearing: bool = False
    fire_rating_minutes: Optional[int] = None
    
    @property
    def length_units(self) -> int:
        return int(((self.end.x - self.start.x) ** 2 + (self.end.y - self.start.y) ** 2) ** 0.5)
    
    @property
    def orientation(self) -> int:
        """Wall orientation in degrees (0, 90, 180, 270)."""
        dx = self.end.x - self.start.x
        dy = self.end.y - self.start.y
        if dx == 0 and dy > 0:
            return 90
        elif dx > 0 and dy == 0:
            return 0
        elif dx == 0 and dy < 0:
            return 270
        elif dx < 0 and dy == 0:
            return 180
        return 0  # Should not happen for orthogonal walls


class OpeningEntity(BaseEntity):
    """Door/window opening entity."""
    entity_type: Literal[EntityType.OPENING] = EntityType.OPENING
    wall_id: str
    opening_type: OpeningType = OpeningType.DOOR
    position_along_wall: float = Field(ge=0.0, le=1.0)  # 0.0 to 1.0
    width_mm: int = Field(default=900, ge=300, le=3000)
    height_mm: int = Field(default=2100, ge=300, le=3000)
    sill_height_mm: int = Field(default=0, ge=0, le=2000)
    swing_direction: str = "left"  # left, right, none (for windows)
    frame_material: str = "wood"
    frame_width_mm: int = Field(default=50, ge=20, le=150)
    fire_rating_minutes: Optional[int] = None
    acoustic_rating_db: Optional[int] = None
    is_accessible: bool = True


class RelationshipEntity(BaseEntity):
    """Relationship between entities."""
    entity_type: Literal[EntityType.RELATIONSHIP] = EntityType.RELATIONSHIP
    relationship_type: str  # adjacency, containment, connection, alignment
    source_id: str
    target_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_required: bool = False
    priority: int = 0


class ConstraintEntity(BaseEntity):
    """Geometric or architectural constraint."""
    entity_type: Literal[EntityType.CONSTRAINT] = EntityType.CONSTRAINT
    constraint_type: str  # dimension, alignment, adjacency, envelope, circulation
    target_ids: list[str] = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_hard: bool = True
    weight: int = 1000
    description: str = ""


# =============================================================================
# Requirements
# =============================================================================

class RequirementEntity(BaseEntity):
    """Structured requirement entity."""
    entity_type: Literal["requirement"] = "requirement"
    requirement_type: RequirementType
    classification: RequirementClassification = RequirementClassification.MANDATORY
    description: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    source: str = "user"  # user, ai, derived, regulatory
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    parent_requirement_id: Optional[str] = None
    related_entity_ids: list[str] = Field(default_factory=list)
    validation_status: ValidationStatus = ValidationStatus.NOT_EVALUATED
    validation_notes: str = ""


# =============================================================================
# CAS Aggregate
# =============================================================================

class CAS(BaseModel):
    """Canonical Architectural Specification - complete project state."""
    project: ProjectEntity
    buildings: list[BuildingEntity] = Field(default_factory=list)
    floors: list[FloorEntity] = Field(default_factory=list)
    rooms: list[RoomEntity] = Field(default_factory=list)
    spaces: list[SpaceEntity] = Field(default_factory=list)
    walls: list[WallEntity] = Field(default_factory=list)
    openings: list[OpeningEntity] = Field(default_factory=list)
    relationships: list[RelationshipEntity] = Field(default_factory=list)
    constraints: list[ConstraintEntity] = Field(default_factory=list)
    requirements: list[RequirementEntity] = Field(default_factory=list)
    
    # Metadata
    cas_version: int = 1
    generated_at: str = Field(default_factory=now_iso)
    generator_fingerprint: str = ""  # Hash of generator code version
    
    def get_entity(self, entity_id: str) -> BaseEntity | None:
        """Find entity by ID across all collections."""
        for collection in [self.buildings, self.floors, self.rooms, self.spaces,
                           self.walls, self.openings, self.relationships,
                           self.constraints, self.requirements]:
            for entity in collection:
                if entity.id == entity_id:
                    return entity
        if self.project.id == entity_id:
            return self.project
        return None
    
    def get_entities_by_type(self, entity_type: EntityType) -> list[BaseEntity]:
        """Get all entities of a specific type."""
        type_map = {
            EntityType.PROJECT: [self.project],
            EntityType.BUILDING: self.buildings,
            EntityType.FLOOR: self.floors,
            EntityType.ROOM: self.rooms,
            EntityType.SPACE: self.spaces,
            EntityType.WALL: self.walls,
            EntityType.OPENING: self.openings,
            EntityType.RELATIONSHIP: self.relationships,
            EntityType.CONSTRAINT: self.constraints,
        }
        return type_map.get(entity_type, [])
    
    def validate_references(self) -> list[str]:
        """Validate all cross-references. Returns list of errors."""
        errors = []
        all_ids = {self.project.id}
        for collection in [self.buildings, self.floors, self.rooms, self.spaces,
                           self.walls, self.openings]:
            for e in collection:
                all_ids.add(e.id)
        
        # Check building references
        for b in self.buildings:
            if b.project_id not in all_ids:
                errors.append(f"Building {b.id} references unknown project {b.project_id}")
        
        # Check floor references
        for f in self.floors:
            if f.building_id not in all_ids:
                errors.append(f"Floor {f.id} references unknown building {f.building_id}")
        
        # Check room references
        for r in self.rooms:
            if r.floor_id not in all_ids:
                errors.append(f"Room {r.id} references unknown floor {r.floor_id}")
            for adj_id in r.required_adjacencies + r.preferred_adjacencies + r.prohibited_adjacencies:
                if adj_id not in all_ids:
                    errors.append(f"Room {r.id} references unknown adjacent room {adj_id}")
        
        # Check space references
        for s in self.spaces:
            if s.floor_id not in all_ids:
                errors.append(f"Space {s.id} references unknown floor {s.floor_id}")
            for room_id in s.connects_rooms:
                if room_id not in all_ids:
                    errors.append(f"Space {s.id} references unknown room {room_id}")
        
        # Check wall references
        for w in self.walls:
            if w.floor_id not in all_ids:
                errors.append(f"Wall {w.id} references unknown floor {w.floor_id}")
        
        # Check opening references
        for o in self.openings:
            if o.wall_id not in all_ids:
                errors.append(f"Opening {o.id} references unknown wall {o.wall_id}")
        
        # Check relationship references
        for rel in self.relationships:
            if rel.source_id not in all_ids or rel.target_id not in all_ids:
                errors.append(f"Relationship {rel.id} references unknown entities")
        
        # Check constraint references
        for c in self.constraints:
            for tid in c.target_ids:
                if tid not in all_ids:
                    errors.append(f"Constraint {c.id} references unknown target {tid}")
        
        return errors


# =============================================================================
# CGS Entities (Geometry Snapshot)
# =============================================================================

class RoomPolygonEntity(BaseModel):
    """Room polygon in CGS."""
    room_id: str
    polygon: Polygon2D
    area_mm2: int
    centroid: Point2D


class WallSolidEntity(BaseModel):
    """Wall solid (extruded polygon) in CGS."""
    wall_id: str
    polygon: Polygon2D  # Wall centerline buffer
    thickness_mm: int
    height_mm: int
    face_left: Polygon2D  # Left face polygon
    face_right: Polygon2D  # Right face polygon


class WallFaceEntity(BaseModel):
    """Wall face entity."""
    wall_id: str
    side: Literal["left", "right"]
    polygon: Polygon2D
    area_mm2: int


class JunctionEntity(BaseModel):
    """Wall junction entity."""
    junction_id: str
    junction_type: WallJunctionType
    wall_ids: list[str] = Field(min_length=2)
    location: Point2D
    angle_degrees: float


class OpeningGeometryEntity(BaseModel):
    """Opening geometry in CGS."""
    opening_id: str
    wall_id: str
    polygon: Polygon2D  # Opening cutout in wall
    frame_polygon: Polygon2D  # Frame geometry
    clearance_polygon: Polygon2D  # Swing/clearance zone


class GeometricRelationshipEntity(BaseModel):
    """Geometric relationship between entities."""
    relationship_id: str
    relationship_type: str  # shares_wall, aligned, adjacent, contains
    entity_ids: list[str] = Field(min_length=2)
    parameters: dict[str, Any] = Field(default_factory=dict)


class EntityMappingEntity(BaseModel):
    """Mapping between CAS and CGS entities."""
    cas_entity_id: str
    cas_entity_type: EntityType
    cgs_entity_ids: list[str] = Field(default_factory=list)


class CGS(BaseModel):
    """Canonical Geometry Snapshot - derived geometry."""
    room_polygons: list[RoomPolygonEntity] = Field(default_factory=list)
    wall_solids: list[WallSolidEntity] = Field(default_factory=list)
    wall_faces: list[WallFaceEntity] = Field(default_factory=list)
    junctions: list[JunctionEntity] = Field(default_factory=list)
    opening_geometries: list[OpeningGeometryEntity] = Field(default_factory=list)
    geometric_relationships: list[GeometricRelationshipEntity] = Field(default_factory=list)
    entity_mappings: list[EntityMappingEntity] = Field(default_factory=list)
    
    # Hashes
    geometry_hash: str = ""  # SHA-256 of all geometry data
    cas_hash: str = ""  # SHA-256 of source CAS
    
    # Metadata
    cgs_version: int = 1
    generated_at: str = Field(default_factory=now_iso)
    generator_fingerprint: str = ""  # Solver + reconstructor version
    solver_provenance: dict[str, Any] = Field(default_factory=dict)