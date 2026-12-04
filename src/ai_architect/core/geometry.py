"""Geometry operations using Shapely for validation and reconstruction."""

from __future__ import annotations

from typing import Any
from shapely.geometry import Polygon, LineString, Point, box, MultiPolygon
from shapely.ops import unary_union, polygonize, snap
from shapely.affinity import translate, rotate
from shapely import is_valid, make_valid, buffer
import math

from .entities import Point2D, Rectangle2D, Polygon2D, PRECISION_UNIT_MM
from ..config.constants import PRECISION_UNIT_MICROMETERS


# =============================================================================
# Conversion Utilities
# =============================================================================

def point2d_to_shapely(point: Point2D) -> Point:
    """Convert Point2D to Shapely Point (in mm)."""
    return Point(point.x * PRECISION_UNIT_MM, point.y * PRECISION_UNIT_MM)


def shapely_to_point2d(point: Point) -> Point2D:
    """Convert Shapely Point to Point2D (in precision units)."""
    return Point2D(x=int(round(point.x / PRECISION_UNIT_MM)), y=int(round(point.y / PRECISION_UNIT_MM)))


def rectangle2d_to_shapely(rect: Rectangle2D) -> Polygon:
    """Convert Rectangle2D to Shapely Polygon (in mm)."""
    x, y = rect.x * PRECISION_UNIT_MM, rect.y * PRECISION_UNIT_MM
    w, h = rect.width * PRECISION_UNIT_MM, rect.height * PRECISION_UNIT_MM
    return box(x, y, x + w, y + h)


def polygon2d_to_shapely(poly: Polygon2D) -> Polygon:
    """Convert Polygon2D to Shapely Polygon (in mm)."""
    coords = [(p.x * PRECISION_UNIT_MM, p.y * PRECISION_UNIT_MM) for p in poly.points]
    return Polygon(coords)


def shapely_to_polygon2d(poly: Polygon) -> Polygon2D:
    """Convert Shapely Polygon to Polygon2D (in precision units)."""
    if poly.exterior is None:
        raise ValueError("Polygon has no exterior ring")
    coords = list(poly.exterior.coords)
    # Remove duplicate closing point
    if coords[0] == coords[-1]:
        coords = coords[:-1]
    points = [Point2D(x=int(round(x / PRECISION_UNIT_MM)), y=int(round(y / PRECISION_UNIT_MM))) for x, y in coords]
    return Polygon2D(points=points)


# =============================================================================
# Geometry Validation
# =============================================================================

def validate_polygon(poly: Polygon2D) -> tuple[bool, list[str]]:
    """Validate a polygon for geometric correctness.
    
    Returns (is_valid, error_messages).
    """
    errors = []
    shapely_poly = polygon2d_to_shapely(poly)
    
    if not shapely_poly.is_valid:
        errors.append(f"Polygon is invalid: {shapely_poly}")
        # Try to make valid
        fixed = make_valid(shapely_poly)
        if fixed.is_valid:
            errors.append("Polygon can be auto-fixed")
        else:
            errors.append("Polygon cannot be auto-fixed")
    
    if shapely_poly.area <= 0:
        errors.append("Polygon has zero or negative area")
    
    if len(poly.points) < 3:
        errors.append("Polygon has fewer than 3 points")
    
    # Check for self-intersections
    if not shapely_poly.is_simple:
        errors.append("Polygon has self-intersections")
    
    return len(errors) == 0, errors


def validate_rectangle(rect: Rectangle2D) -> tuple[bool, list[str]]:
    """Validate a rectangle."""
    errors = []
    if rect.width <= 0 or rect.height <= 0:
        errors.append("Rectangle has non-positive dimensions")
    if rect.orientation not in (0, 90, 180, 270):
        errors.append(f"Unsupported orientation: {rect.orientation}")
    return len(errors) == 0, errors


def validate_no_overlap(rect1: Rectangle2D, rect2: Rectangle2D, tolerance_mm: float = 0.1) -> bool:
    """Check if two rectangles overlap (with tolerance)."""
    poly1 = rectangle2d_to_shapely(rect1)
    poly2 = rectangle2d_to_shapely(rect2)
    # Buffer by negative tolerance to allow touching
    tol = tolerance_mm
    return not poly1.buffer(-tol).intersects(poly2.buffer(-tol))


def validate_containment(container: Rectangle2D, contained: Rectangle2D) -> bool:
    """Check if container fully contains contained."""
    poly_container = rectangle2d_to_shapely(container)
    poly_contained = rectangle2d_to_shapely(contained)
    return poly_container.contains(poly_contained)


# =============================================================================
# Wall Geometry Generation
# =============================================================================

def generate_wall_polygon(start: Point2D, end: Point2D, thickness_mm: float) -> Polygon:
    """Generate wall polygon (buffered line) in mm coordinates."""
    line = LineString([
        (start.x * PRECISION_UNIT_MM, start.y * PRECISION_UNIT_MM),
        (end.x * PRECISION_UNIT_MM, end.y * PRECISION_UNIT_MM)
    ])
    # Buffer by half thickness on each side
    return line.buffer(thickness_mm / 2.0, cap_style=2, join_style=2)  # flat caps, mitre joins


def generate_wall_faces(start: Point2D, end: Point2D, thickness_mm: float, height_mm: float) -> tuple[Polygon, Polygon]:
    """Generate left and right face polygons for a wall."""
    wall_poly = generate_wall_polygon(start, end, thickness_mm)
    # For orthogonal walls, faces are the long edges
    # This is simplified - real implementation would compute actual face geometry
    return wall_poly, wall_poly  # Placeholder


def compute_wall_junctions(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect wall junctions (L, T, cross, external).
    
    Args:
        walls: List of dicts with keys: id, start, end, thickness_mm
    
    Returns:
        List of junction dicts with keys: type, wall_ids, location
    """
    junctions = []
    # Simplified junction detection - real implementation would be more robust
    for i, w1 in enumerate(walls):
        for w2 in walls[i+1:]:
            # Check if walls share an endpoint
            if (w1["start"] == w2["start"] or w1["start"] == w2["end"] or
                w1["end"] == w2["start"] or w1["end"] == w2["end"]):
                # Determine junction type by counting connections
                connected = sum(1 for w in walls if w["id"] in (w1["id"], w2["id"]) and
                               (w["start"] == w1["start"] or w["start"] == w1["end"] or
                                w["end"] == w1["start"] or w["end"] == w1["end"]))
                if connected == 2:
                    jtype = "l_junction"
                elif connected == 3:
                    jtype = "t_junction"
                elif connected >= 4:
                    jtype = "cross_junction"
                else:
                    jtype = "external"
                
                junctions.append({
                    "type": jtype,
                    "wall_ids": [w1["id"], w2["id"]],
                    "location": w1["start"]  # Simplified
                })
    return junctions


# =============================================================================
# Opening Geometry
# =============================================================================

def generate_opening_cutout(wall_start: Point2D, wall_end: Point2D, 
                           position: float, width_mm: float, height_mm: float,
                           wall_thickness_mm: float) -> Polygon:
    """Generate opening cutout polygon in wall coordinates."""
    # Wall vector
    wx = (wall_end.x - wall_start.x) * PRECISION_UNIT_MM
    wy = (wall_end.y - wall_start.y) * PRECISION_UNIT_MM
    wall_len = math.hypot(wx, wy)
    
    if wall_len == 0:
        raise ValueError("Zero-length wall")
    
    # Unit vector along wall
    ux, uy = wx / wall_len, wy / wall_len
    # Perpendicular vector (normal)
    nx, ny = -uy, ux
    
    # Opening center along wall
    cx = wall_start.x * PRECISION_UNIT_MM + ux * wall_len * position
    cy = wall_start.y * PRECISION_UNIT_MM + uy * wall_len * position
    
    # Opening corners (in wall plane)
    half_w = width_mm / 2.0
    half_t = wall_thickness_mm / 2.0
    
    # Four corners of opening cutout
    corners = [
        (cx - ux * half_w - nx * half_t, cy - uy * half_w - ny * half_t),
        (cx + ux * half_w - nx * half_t, cy + uy * half_w - ny * half_t),
        (cx + ux * half_w + nx * half_t, cy + uy * half_w + ny * half_t),
        (cx - ux * half_w + nx * half_t, cy - uy * half_w + ny * half_t),
    ]
    
    return Polygon(corners)


def generate_door_swing(wall_start: Point2D, wall_end: Point2D,
                       position: float, width_mm: float, height_mm: float,
                       swing_direction: str) -> Polygon:
    """Generate door swing clearance polygon."""
    # Similar to opening but extends into room
    # Simplified implementation
    return generate_opening_cutout(wall_start, wall_end, position, width_mm, height_mm * 2, 100)


# =============================================================================
# Room Polygon from Walls
# =============================================================================

def reconstruct_room_polygon(room_rect: Rectangle2D, walls: list[dict], 
                            openings: list[dict]) -> Polygon2D:
    """Reconstruct room polygon from rectangle minus openings."""
    room_poly = rectangle2d_to_shapely(room_rect)
    
    # Subtract opening cutouts
    for opening in openings:
        if opening.get("wall_id") in [w["id"] for w in walls]:
            cutout = generate_opening_cutout(
                Point2D(x=opening["wall_start_x"], y=opening["wall_start_y"]),
                Point2D(x=opening["wall_end_x"], y=opening["wall_end_y"]),
                opening["position"],
                opening["width_mm"],
                opening["height_mm"],
                opening["wall_thickness_mm"]
            )
            room_poly = room_poly.difference(cutout)
    
    # Ensure valid
    if not room_poly.is_valid:
        room_poly = make_valid(room_poly)
    
    return shapely_to_polygon2d(room_poly)


# =============================================================================
# Residual Space Detection
# =============================================================================

def detect_residual_spaces(building_poly: Polygon, room_polys: list[Polygon], 
                          wall_polys: list[Polygon], min_area_mm2: float = 10000) -> list[Polygon]:
    """Detect residual spaces not assigned to rooms."""
    # Union of all rooms and walls
    occupied = unary_union(room_polys + wall_polys)
    # Difference from building
    residual = building_poly.difference(occupied)
    
    if residual.is_empty:
        return []
    
    # Polygonize to get individual residual spaces
    if residual.geom_type == "Polygon":
        residuals = [residual]
    else:
        residuals = list(residual.geoms)
    
    # Filter by minimum area
    return [r for r in residuals if r.area >= min_area_mm2]


# =============================================================================
# Circulation Graph
# =============================================================================

def build_circulation_graph(rooms: list[dict], doors: list[dict]) -> dict[str, list[str]]:
    """Build adjacency graph from rooms and doors.
    
    Args:
        rooms: List of room dicts with 'id' and 'geometry'
        doors: List of door dicts with 'id', 'room1_id', 'room2_id'
    
    Returns:
        Adjacency dict: room_id -> list of connected room_ids
    """
    graph = {room["id"]: [] for room in rooms}
    
    for door in doors:
        r1, r2 = door.get("room1_id"), door.get("room2_id")
        if r1 and r2 and r1 in graph and r2 in graph:
            if r2 not in graph[r1]:
                graph[r1].append(r2)
            if r1 not in graph[r2]:
                graph[r2].append(r1)
    
    return graph


def check_reachability(graph: dict[str, list[str]], start: str, targets: list[str]) -> dict[str, bool]:
    """Check reachability from start room to targets using BFS."""
    visited = set()
    queue = [start]
    visited.add(start)
    
    while queue:
        current = queue.pop(0)
        for neighbor in graph.get(current, []):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    
    return {target: target in visited for target in targets}


def find_disconnected_rooms(graph: dict[str, list[str]]) -> list[str]:
    """Find rooms not connected to the main circulation graph."""
    if not graph:
        return []
    
    # Find largest connected component
    all_rooms = set(graph.keys())
    components = []
    
    while all_rooms:
        start = all_rooms.pop()
        component = {start}
        queue = [start]
        
        while queue:
            current = queue.pop(0)
            for neighbor in graph.get(current, []):
                if neighbor in all_rooms:
                    all_rooms.remove(neighbor)
                    component.add(neighbor)
                    queue.append(neighbor)
        
        components.append(component)
    
    # Largest component is "main"
    main = max(components, key=len) if components else set()
    disconnected = set()
    for comp in components:
        if comp != main:
            disconnected.update(comp)
    
    return list(disconnected)