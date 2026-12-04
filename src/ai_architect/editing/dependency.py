"""Dependency analysis for edits."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from collections import defaultdict, deque

from ..core.entities import CAS, EntityType
from .commands import EditCommand


@dataclass
class DependencyGraph:
    """Graph of entity dependencies."""
    edges: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    reverse_edges: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    
    def add_dependency(self, from_id: str, to_id: str) -> None:
        """Add dependency: from_id depends on to_id."""
        self.edges[from_id].add(to_id)
        self.reverse_edges[to_id].add(from_id)
    
    def get_dependencies(self, entity_id: str) -> set[str]:
        """Get entities that entity_id depends on."""
        return self.edges.get(entity_id, set())
    
    def get_dependents(self, entity_id: str) -> set[str]:
        """Get entities that depend on entity_id."""
        return self.reverse_edges.get(entity_id, set())
    
    def has_cycle(self) -> bool:
        """Check for circular dependencies."""
        visited = set()
        rec_stack = set()
        
        def dfs(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)
            for neighbor in self.edges.get(node, set()):
                if neighbor not in visited:
                    if dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True
            rec_stack.remove(node)
            return False
        
        for node in self.edges:
            if node not in visited:
                if dfs(node):
                    return True
        return False
    
    def topological_sort(self) -> list[str]:
        """Return topological order (dependencies first, dependents last).
        
        Edges are "depends on": A -> B means A depends on B, so B should come before A.
        """
        # Compute in-degree for reverse edges (dependents -> dependencies)
        in_degree = defaultdict(int)
        all_nodes = set(self.edges.keys()) | set().union(*self.edges.values())
        
        for node in all_nodes:
            if node not in in_degree:
                in_degree[node] = 0
        
        for node, deps in self.edges.items():
            for dep in deps:
                # node depends on dep, so dep should come before node
                # This means dep has an outgoing edge to node in the "comes before" graph
                in_degree[node] += 1
        
        queue = deque([n for n, d in in_degree.items() if d == 0])
        result = []
        
        while queue:
            node = queue.popleft()
            result.append(node)
            # Node comes before its dependents
            for dependent, deps in self.edges.items():
                if node in deps:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)
        
        if len(result) != len(all_nodes):
            # Cycle detected, return partial order
            pass
        
        return result


def build_dependency_graph(cas: CAS) -> DependencyGraph:
    """Build dependency graph from CAS."""
    graph = DependencyGraph()
    
    # Building -> Floors
    for building in cas.buildings:
        for floor in cas.floors:
            if floor.building_id == building.id:
                graph.add_dependency(floor.id, building.id)
    
    # Floor -> Rooms/Spaces/Walls
    for floor in cas.floors:
        for room in cas.rooms:
            if room.floor_id == floor.id:
                graph.add_dependency(room.id, floor.id)
        for space in cas.spaces:
            if space.floor_id == floor.id:
                graph.add_dependency(space.id, floor.id)
        for wall in cas.walls:
            if wall.floor_id == floor.id:
                graph.add_dependency(wall.id, floor.id)
    
    # Walls -> Openings
    for wall in cas.walls:
        for opening in cas.openings:
            if opening.wall_id == wall.id:
                graph.add_dependency(opening.id, wall.id)
    
    # Room adjacencies
    for room in cas.rooms:
        for adj_id in room.required_adjacencies + room.preferred_adjacencies:
            graph.add_dependency(room.id, adj_id)
    
    # Relationships
    for rel in cas.relationships:
        graph.add_dependency(rel.source_id, rel.target_id)
    
    # Constraints
    for constraint in cas.constraints:
        for target_id in constraint.target_ids:
            graph.add_dependency(constraint.id, target_id)
    
    return graph


def analyze_edit_impact(command: EditCommand, cas: CAS, 
                        dep_graph: DependencyGraph) -> tuple[set[str], set[str]]:
    """Analyze impact of an edit command.
    
    Returns (directly_affected, indirectly_affected).
    """
    directly_affected = {command.target_id}
    
    # Get all dependents (entities that depend on target)
    indirectly_affected = set()
    visited = set()
    queue = deque([command.target_id])
    
    while queue:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)
        
        dependents = dep_graph.get_dependents(current)
        for dep in dependents:
            if dep not in directly_affected:
                indirectly_affected.add(dep)
                queue.append(dep)
    
    # Also consider dependencies (entities the target depends on) for certain edit types
    # For move/resize commands, dependencies might be affected if constraints are violated
    if command.command_type in ("move_room", "resize_room", "move_wall", "resize_wall"):
        dependencies = dep_graph.get_dependencies(command.target_id)
        for dep in dependencies:
            if dep not in directly_affected:
                indirectly_affected.add(dep)
    
    return directly_affected, indirectly_affected


def find_conflicts(commands: list[EditCommand], cas: CAS,
                   dep_graph: DependencyGraph) -> list[tuple[EditCommand, EditCommand, str]]:
    """Find conflicts between commands."""
    conflicts = []
    
    for i, cmd1 in enumerate(commands):
        for cmd2 in commands[i+1:]:
            # Same target entity
            if cmd1.target_id == cmd2.target_id:
                conflicts.append((cmd1, cmd2, "same_target"))
            
            # Check dependency conflicts
            deps1 = dep_graph.get_dependencies(cmd1.target_id)
            deps2 = dep_graph.get_dependencies(cmd2.target_id)
            
            # If one command's target depends on another's target
            if cmd1.target_id in deps2:
                conflicts.append((cmd1, cmd2, "dependency_conflict"))
            if cmd2.target_id in deps1:
                conflicts.append((cmd2, cmd1, "dependency_conflict"))
    
    return conflicts


def compute_edit_order(commands: list[EditCommand], dep_graph: DependencyGraph) -> list[EditCommand]:
    """Compute safe execution order for commands."""
    # Build subgraph of command targets
    subgraph = DependencyGraph()
    target_ids = {cmd.target_id for cmd in commands}
    
    for cmd in commands:
        deps = dep_graph.get_dependencies(cmd.target_id)
        for dep in deps:
            if dep in target_ids:
                subgraph.add_dependency(cmd.target_id, dep)
    
    # Topological sort
    sorted_ids = subgraph.topological_sort()
    
    # Map back to commands
    id_to_cmd = {cmd.target_id: cmd for cmd in commands}
    ordered = []
    for eid in sorted_ids:
        if eid in id_to_cmd:
            ordered.append(id_to_cmd[eid])
    
    # Add any remaining (cycles)
    for cmd in commands:
        if cmd not in ordered:
            ordered.append(cmd)
    
    return ordered