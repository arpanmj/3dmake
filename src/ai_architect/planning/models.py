"""Planning constraint models for OR-Tools CP-SAT."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from enum import Enum
from pydantic import BaseModel, Field

from ..core.entities import Rectangle2D, Point2D, Orientation
from ..config.constants import (
    SUPPORTED_ORIENTATIONS,
    MAX_COORDINATE_UNITS,
    MIN_COORDINATE_UNITS,
    PRECISION_UNIT_MM,
    OPTIMIZATION_WEIGHTS,
)


class ConstraintType(str, Enum):
    """Types of planning constraints."""
    FOOTPRINT = "footprint"
    ROOM_DIMENSIONS = "room_dimensions"
    ROOM_POSITION = "room_position"
    ROOM_ORIENTATION = "room_orientation"
    NON_OVERLAP = "non_overlap"
    ADJACENCY = "adjacency"
    SHARED_WALL = "shared_wall"
    ENVELOPE = "envelope"
    CIRCULATION = "circulation"
    DOOR_HOST = "door_host"
    WINDOW_HOST = "window_host"


@dataclass
class RoomVariable:
    """CP-SAT variables for a room."""
    room_id: str
    x: Any  # IntVar
    y: Any  # IntVar
    width: Any  # IntVar
    height: Any  # IntVar
    orientation: Any  # IntVar (0 or 90)


@dataclass
class PlanningProblem:
    """Complete planning problem definition."""
    # Building footprint
    footprint: Rectangle2D
    
    # Rooms to place
    rooms: list["RoomSpec"] = field(default_factory=list)
    
    # Adjacency requirements: (room_id1, room_id2, side) where side in {N,S,E,W,Any}
    adjacencies: list[tuple[str, str, str]] = field(default_factory=list)
    
    # Required shared walls: (room_id1, room_id2)
    shared_walls: list[tuple[str, str]] = field(default_factory=list)
    
    # Fixed room positions (pinned)
    fixed_rooms: dict[str, Rectangle2D] = field(default_factory=dict)
    
    # Circulation requirements
    circulation_paths: list[tuple[str, str]] = field(default_factory=list)  # (from_room, to_room)
    
    # Door/window host walls
    door_hosts: list[tuple[str, str]] = field(default_factory=list)  # (opening_id, wall_id)
    window_hosts: list[tuple[str, str]] = field(default_factory=list)
    
    # Optimization weights
    weights: dict[str, int] = field(default_factory=lambda: OPTIMIZATION_WEIGHTS.copy())
    
    # Solver settings
    timeout_seconds: int = 30
    max_solutions: int = 10
    deterministic_seed: int = 42


@dataclass
class RoomSpec:
    """Room specification for planning."""
    room_id: str
    room_type: str
    min_width: int
    max_width: int
    min_height: int
    max_height: int
    min_area: int | None = None
    max_area: int | None = None
    fixed_orientation: Orientation | None = None
    preferred_orientation: Orientation | None = None
    is_circulation: bool = False
    pinned: bool = False
    pinned_rect: Rectangle2D | None = None


@dataclass
class SolverSolution:
    """Single solver solution."""
    solution_id: int
    rooms: dict[str, Rectangle2D]  # room_id -> placed rectangle
    objective_value: int
    status: str  # OPTIMAL, FEASIBLE, INFEASIBLE
    solve_time_ms: int
    solver_stats: dict[str, Any] = field(default_factory=dict)


@dataclass
class SolverResult:
    """Complete solver result with multiple solutions."""
    problem: PlanningProblem
    solutions: list[SolverSolution] = field(default_factory=list)
    best_solution: SolverSolution | None = None
    status: str = "UNKNOWN"
    total_time_ms: int = 0
    solver_provenance: dict[str, Any] = field(default_factory=dict)


# =============================================================================
# Problem Building Helpers
# =============================================================================

def build_planning_problem_from_cas(cas: Any, 
                                     pinned_rooms: dict[str, Rectangle2D] | None = None) -> PlanningProblem:
    """Build PlanningProblem from CAS entities."""
    from ..core.entities import CAS
    
    if not isinstance(cas, CAS):
        raise TypeError("Expected CAS object")
    
    # Get building footprint (assume single building for now)
    if not cas.buildings:
        raise ValueError("No buildings in CAS")
    
    building = cas.buildings[0]
    footprint = building.footprint
    
    # Convert rooms to RoomSpec
    rooms = []
    for room in cas.rooms:
        geom = room.geometry
        spec = RoomSpec(
            room_id=room.id,
            room_type=room.room_type,
            min_width=geom.width,
            max_width=geom.width,
            min_height=geom.height,
            max_height=geom.height,
            min_area=room.min_area_mm2 // (PRECISION_UNIT_MM * PRECISION_UNIT_MM) if room.min_area_mm2 else None,
            max_area=room.max_area_mm2 // (PRECISION_UNIT_MM * PRECISION_UNIT_MM) if room.max_area_mm2 else None,
            fixed_orientation=room.required_orientation,
            is_circulation=room.is_circulation,
        )
        rooms.append(spec)
    
    # Build adjacencies from relationships
    adjacencies = []
    shared_walls = []
    for rel in cas.relationships:
        if rel.relationship_type == "adjacency":
            side = rel.parameters.get("side", "any")
            adjacencies.append((rel.source_id, rel.target_id, side))
        elif rel.relationship_type == "shared_wall":
            shared_walls.append((rel.source_id, rel.target_id))
    
    # Circulation paths
    circulation_paths = []
    for space in cas.spaces:
        if space.connects_rooms:
            for i, r1 in enumerate(space.connects_rooms):
                for r2 in space.connects_rooms[i+1:]:
                    circulation_paths.append((r1, r2))
    
    return PlanningProblem(
        footprint=footprint,
        rooms=rooms,
        adjacencies=adjacencies,
        shared_walls=shared_walls,
        circulation_paths=circulation_paths,
        fixed_rooms=pinned_rooms or {},
    )


def room_spec_from_entity(room: Any) -> RoomSpec:
    """Create RoomSpec from RoomEntity."""
    geom = room.geometry
    return RoomSpec(
        room_id=room.id,
        room_type=room.room_type,
        min_width=geom.width,
        max_width=geom.width,
        min_height=geom.height,
        max_height=geom.height,
        min_area=room.min_area_mm2 // (PRECISION_UNIT_MM * PRECISION_UNIT_MM) if room.min_area_mm2 else None,
        max_area=room.max_area_mm2 // (PRECISION_UNIT_MM * PRECISION_UNIT_MM) if room.max_area_mm2 else None,
        fixed_orientation=room.required_orientation,
        is_circulation=room.is_circulation,
    )


# =============================================================================
# Solution Validation
# =============================================================================

def validate_solution(problem: PlanningProblem, solution: SolverSolution) -> tuple[bool, list[str]]:
    """Validate a solver solution against problem constraints."""
    errors = []
    
    # Check all rooms placed
    for room_spec in problem.rooms:
        if room_spec.room_id not in solution.rooms:
            errors.append(f"Room {room_spec.room_id} not placed")
            continue
        
        rect = solution.rooms[room_spec.room_id]
        
        # Check dimensions
        if rect.width < room_spec.min_width or rect.width > room_spec.max_width:
            errors.append(f"Room {room_spec.room_id} width {rect.width} outside [{room_spec.min_width}, {room_spec.max_width}]")
        if rect.height < room_spec.min_height or rect.height > room_spec.max_height:
            errors.append(f"Room {room_spec.room_id} height {rect.height} outside [{room_spec.min_height}, {room_spec.max_height}]")
        
        # Check area
        area = rect.width * rect.height
        if room_spec.min_area and area < room_spec.min_area:
            errors.append(f"Room {room_spec.room_id} area {area} < min {room_spec.min_area}")
        if room_spec.max_area and area > room_spec.max_area:
            errors.append(f"Room {room_spec.room_id} area {area} > max {room_spec.max_area}")
        
        # Check orientation
        if room_spec.fixed_orientation is not None and rect.orientation != room_spec.fixed_orientation:
            errors.append(f"Room {room_spec.room_id} orientation {rect.orientation} != fixed {room_spec.fixed_orientation}")
        
        # Check pinned
        if room_spec.pinned and room_spec.pinned_rect:
            if (rect.x != room_spec.pinned_rect.x or rect.y != room_spec.pinned_rect.y or
                rect.width != room_spec.pinned_rect.width or rect.height != room_spec.pinned_rect.height):
                errors.append(f"Room {room_spec.room_id} moved from pinned position")
    
    # Check non-overlap
    room_rects = list(solution.rooms.values())
    for i, r1 in enumerate(room_rects):
        for r2 in room_rects[i+1:]:
            if rectangles_overlap(r1, r2):
                errors.append(f"Rooms overlap: {r1} and {r2}")
    
    # Check footprint containment
    for rect in solution.rooms.values():
        if not rectangle_in_footprint(rect, problem.footprint):
            errors.append(f"Room {rect} outside footprint")
    
    # Check adjacencies
    for room_id1, room_id2, side in problem.adjacencies:
        if room_id1 in solution.rooms and room_id2 in solution.rooms:
            if not rooms_adjacent(solution.rooms[room_id1], solution.rooms[room_id2], side):
                errors.append(f"Rooms {room_id1} and {room_id2} not adjacent on side {side}")
    
    return len(errors) == 0, errors


def rectangles_overlap(r1: Rectangle2D, r2: Rectangle2D) -> bool:
    """Check if two rectangles overlap (not just touch)."""
    return not (r1.x + r1.width <= r2.x or r2.x + r2.width <= r1.x or
                r1.y + r1.height <= r2.y or r2.y + r2.height <= r1.y)


def rectangle_in_footprint(rect: Rectangle2D, footprint: Rectangle2D) -> bool:
    """Check if rectangle is within footprint."""
    return (rect.x >= footprint.x and rect.y >= footprint.y and
            rect.x + rect.width <= footprint.x + footprint.width and
            rect.y + rect.height <= footprint.y + footprint.height)


def rooms_adjacent(r1: Rectangle2D, r2: Rectangle2D, side: str) -> bool:
    """Check if two rooms are adjacent on specified side."""
    # side: N, S, E, W, or Any
    if side == "Any":
        return (r1.x + r1.width == r2.x or r2.x + r2.width == r1.x or
                r1.y + r1.height == r2.y or r2.y + r2.height == r1.y)
    
    # Check specific side adjacency
    if side == "N":  # r1 north of r2 (r1 above r2)
        return r1.y == r2.y + r2.height and intervals_overlap(r1.x, r1.width, r2.x, r2.width)
    elif side == "S":  # r1 south of r2
        return r1.y + r1.height == r2.y and intervals_overlap(r1.x, r1.width, r2.x, r2.width)
    elif side == "E":  # r1 east of r2
        return r1.x == r2.x + r2.width and intervals_overlap(r1.y, r1.height, r2.y, r2.height)
    elif side == "W":  # r1 west of r2
        return r1.x + r1.width == r2.x and intervals_overlap(r1.y, r1.height, r2.y, r2.height)
    
    return False


def intervals_overlap(a1: int, l1: int, a2: int, l2: int) -> bool:
    """Check if two 1D intervals overlap."""
    return not (a1 + l1 <= a2 or a2 + l2 <= a1)