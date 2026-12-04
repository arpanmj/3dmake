"""Circulation and access analysis."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from collections import defaultdict, deque

from ..core.entities import CAS, CGS, RoomEntity, SpaceEntity, OpeningEntity
from ..core.geometry import (build_circulation_graph, check_reachability, 
                             find_disconnected_rooms, generate_opening_cutout,
                             Point2D, Rectangle2D)
from ..core.entities import OpeningEntity, WallEntity


@dataclass
class CirculationGraph:
    """Space-based circulation graph."""
    nodes: dict[str, dict] = field(default_factory=dict)  # node_id -> {type, name, geometry}
    edges: list[tuple[str, str, dict]] = field(default_factory=list)  # (from, to, metadata)
    adjacency: dict[str, list[str]] = field(default_factory=dict)
    
    def add_node(self, node_id: str, node_type: str, name: str, geometry: Any = None) -> None:
        self.nodes[node_id] = {"type": node_type, "name": name, "geometry": geometry}
        if node_id not in self.adjacency:
            self.adjacency[node_id] = []
    
    def add_edge(self, from_id: str, to_id: str, metadata: dict | None = None) -> None:
        self.edges.append((from_id, to_id, metadata or {}))
        if from_id not in self.adjacency:
            self.adjacency[from_id] = []
        if to_id not in self.adjacency:
            self.adjacency[to_id] = []
        if to_id not in self.adjacency[from_id]:
            self.adjacency[from_id].append(to_id)
        if from_id not in self.adjacency[to_id]:
            self.adjacency[to_id].append(from_id)
    
    def get_neighbors(self, node_id: str) -> list[str]:
        return self.adjacency.get(node_id, [])
    
    def is_connected(self, from_id: str, to_id: str) -> bool:
        """Check if two nodes are connected (any path)."""
        visited = set()
        queue = deque([from_id])
        while queue:
            current = queue.popleft()
            if current == to_id:
                return True
            if current in visited:
                continue
            visited.add(current)
            queue.extend(self.get_neighbors(current))
        return False
    
    def shortest_path(self, from_id: str, to_id: str) -> list[str] | None:
        """Find shortest path between nodes."""
        if from_id == to_id:
            return [from_id]
        
        visited = {from_id}
        queue = deque([(from_id, [from_id])])
        
        while queue:
            current, path = queue.popleft()
            for neighbor in self.get_neighbors(current):
                if neighbor == to_id:
                    return path + [neighbor]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        
        return None


def build_circulation_graph_from_cas(cas: CAS) -> CirculationGraph:
    """Build circulation graph from CAS."""
    graph = CirculationGraph()
    
    # Add rooms as nodes
    for room in cas.rooms:
        graph.add_node(room.id, "room", room.name, room.geometry)
    
    # Add spaces as nodes
    for space in cas.spaces:
        graph.add_node(space.id, "space", space.name, space.geometry)
    
    # Add edges from relationships
    for rel in cas.relationships:
        if rel.relationship_type in ["adjacency", "connection", "access"]:
            graph.add_edge(rel.source_id, rel.target_id, {
                "type": rel.relationship_type,
                "parameters": rel.parameters,
            })
    
    # Add edges from openings (doors connect rooms)
    _add_door_edges_from_cas(graph, cas)
    
    return graph


def build_circulation_graph_from_cgs(cgs: CGS) -> CirculationGraph:
    """Build circulation graph from CGS (more accurate geometry)."""
    graph = CirculationGraph()
    
    # Add room polygons as nodes
    for room_poly in cgs.room_polygons:
        graph.add_node(room_poly.room_id, "room", room_poly.room_id, room_poly.polygon)
    
    # Add edges from geometric relationships
    for geom_rel in cgs.geometric_relationships:
        if geom_rel.relationship_type in ["adjacency", "shares_wall", "connected"]:
            if len(geom_rel.entity_ids) >= 2:
                graph.add_edge(geom_rel.entity_ids[0], geom_rel.entity_ids[1], {
                    "type": geom_rel.relationship_type,
                })
    
    # Add edges from door openings
    _add_door_edges_from_cgs(graph, cgs)
    
    return graph


def _add_door_edges_from_cas(graph: CirculationGraph, cas: CAS) -> None:
    """Add door-based edges from CAS."""
    # Build wall-to-rooms mapping
    wall_to_rooms = {}
    for wall in cas.walls:
        wall_to_rooms[wall.id] = []
    
    # For each room, find walls it uses
    # This is simplified - in practice would use geometry
    for room in cas.rooms:
        for wall in cas.walls:
            if wall.floor_id == room.floor_id:
                # Check if wall bounds room (simplified)
                wall_to_rooms[wall.id].append(room.id)
    
    # Add edges for doors
    for opening in cas.openings:
        if opening.opening_type.value == "door":
            connected_rooms = wall_to_rooms.get(opening.wall_id, [])
            if len(connected_rooms) >= 2:
                for i, r1 in enumerate(connected_rooms):
                    for r2 in connected_rooms[i+1:]:
                        graph.add_edge(r1, r2, {
                            "type": "door_access",
                            "opening_id": opening.id,
                        })


def _add_door_edges_from_cgs(graph: CirculationGraph, cgs: CGS) -> None:
    """Add door-based edges from CGS."""
    # Build opening-to-rooms mapping from CGS
    opening_to_rooms = {}
    
    for opening_geom in cgs.opening_geometries:
        if opening_geom.opening_type == "door":
            # Find rooms adjacent to this wall
            wall_id = opening_geom.wall_id
            connected_rooms = []
            
            # Check room polygons for adjacency to wall
            for room_poly in cgs.room_polygons:
                # Simplified: check if room shares wall
                pass
            
            opening_to_rooms[opening_geom.opening_id] = connected_rooms
    
    # Add edges for doors
    for opening_id, rooms in opening_to_rooms.items():
        if len(rooms) >= 2:
            for i, r1 in enumerate(rooms):
                for r2 in rooms[i+1:]:
                    graph.add_edge(r1, r2, {
                        "type": "door_access",
                        "opening_id": opening_id,
                    })


def _door_connects_rooms(opening: OpeningEntity, cas: CAS) -> tuple[str | None, str | None]:
    """Find the two rooms connected by a door."""
    wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
    if not wall:
        return None, None
    
    # Find rooms on either side of the wall
    rooms_on_wall = []
    for room in cas.rooms:
        if room.floor_id != wall.floor_id:
            continue
        # Check if room geometry is adjacent to wall
        # Simplified check
        pass
    
    if len(rooms_on_wall) >= 2:
        return rooms_on_wall[0], rooms_on_wall[1]
    return None, None


def build_circulation_graph_from_cgs(cgs: CGS) -> CirculationGraph:
    """Build circulation graph from CGS (more accurate geometry)."""
    graph = CirculationGraph()
    
    # Add room polygons as nodes
    for room_poly in cgs.room_polygons:
        graph.add_node(room_poly.room_id, "room", room_poly.room_id, room_poly.polygon)
    
    # Add edges from geometric relationships
    for geom_rel in cgs.geometric_relationships:
        if geom_rel.relationship_type in ["adjacency", "shares_wall", "connected"]:
            if len(geom_rel.entity_ids) >= 2:
                graph.add_edge(geom_rel.entity_ids[0], geom_rel.entity_ids[1], {
                    "type": geom_rel.relationship_type,
                })
    
    return graph


def analyze_circulation(graph: CirculationGraph, 
                        required_connections: list[tuple[str, str]]) -> dict[str, Any]:
    """Analyze circulation for required connections."""
    results = {
        "connected": [],
        "disconnected": [],
        "paths": {},
        "all_reachable": True,
    }
    
    for from_id, to_id in required_connections:
        if graph.is_connected(from_id, to_id):
            results["connected"].append((from_id, to_id))
            path = graph.shortest_path(from_id, to_id)
            if path:
                results["paths"][(from_id, to_id)] = path
        else:
            results["disconnected"].append((from_id, to_id))
            results["all_reachable"] = False
    
    return results


def find_circulation_issues(cas: CAS) -> list[dict[str, Any]]:
    """Find circulation issues in CAS."""
    issues = []
    
    # Build graph
    graph = build_circulation_graph_from_cas(cas)
    
    # Check for disconnected rooms
    all_rooms = [r.id for r in cas.rooms if not r.is_circulation]
    if len(all_rooms) > 1:
        # Check if all rooms reachable from first
        reachable = check_reachability(graph.adjacency, all_rooms[0], all_rooms[1:])
        for room_id, is_reachable in reachable.items():
            if not is_reachable:
                issues.append({
                    "type": "disconnected_room",
                    "room_id": room_id,
                    "severity": "error",
                    "message": f"Room {room_id} not reachable from main circulation",
                })
    
    # Check external access
    external_access_rooms = [r for r in cas.rooms if r.is_external_access]
    if not external_access_rooms:
        issues.append({
            "type": "no_external_access",
            "severity": "error",
            "message": "No rooms marked with external access",
        })
    
    # Check circulation spaces
    circulation_spaces = [s for s in cas.spaces if s.space_type == "corridor"]
    if not circulation_spaces and len(cas.rooms) > 3:
        issues.append({
            "type": "missing_circulation",
            "severity": "warning",
            "message": "No dedicated circulation spaces for multi-room layout",
        })
    
    return issues


def validate_mandatory_access(cas: CAS, requirements: list[Any]) -> tuple[bool, list[str]]:
    """Validate mandatory access requirements."""
    errors = []
    
    # Build graph
    graph = build_circulation_graph_from_cas(cas)
    
    for req in requirements:
        if hasattr(req, 'requirement_type') and req.requirement_type.value == "access":
            params = req.parameters
            from_id = params.get("from_id")
            to_id = params.get("to_id")
            
            if from_id and to_id:
                if not graph.is_connected(from_id, to_id):
                    errors.append(f"Mandatory access not satisfied: {from_id} -> {to_id}")
    
    return len(errors) == 0, errors


def compute_travel_distances(graph: CirculationGraph, 
                             start_room: str) -> dict[str, float]:
    """Compute travel distances from start room to all others."""
    distances = {start_room: 0.0}
    visited = {start_room}
    queue = deque([(start_room, 0.0)])
    
    while queue:
        current, dist = queue.popleft()
        for neighbor in graph.get_neighbors(current):
            if neighbor not in visited:
                # Estimate distance (simplified: 1 unit per edge)
                # In real implementation, use geometry
                new_dist = dist + 1.0
                distances[neighbor] = new_dist
                visited.add(neighbor)
                queue.append((neighbor, new_dist))
    
    return distances