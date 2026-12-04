"""OR-Tools CP-SAT constraint solver for architectural planning."""

from __future__ import annotations

import time
from typing import Any
from dataclasses import dataclass
from ortools.sat.python import cp_model

from .models import (
    PlanningProblem, RoomSpec, SolverSolution, SolverResult,
    RoomVariable, validate_solution,
)


class ArchitecturalSolver:
    """CP-SAT solver for architectural floor plan generation."""
    
    def __init__(self, timeout_seconds: int = 30, seed: int = 42):
        self.timeout_seconds = timeout_seconds
        self.seed = seed
        self._model: cp_model.CpModel | None = None
        self._solver: cp_model.CpSolver | None = None
        self._variables: dict[str, RoomVariable] = {}
        self._solution_callback: cp_model.CpSolverSolutionCallback | None = None
        self._solutions: list[SolverSolution] = []
        self._max_solutions = 10
        self._cancelled = False
        self._problem: PlanningProblem | None = None
    
    def _get_room_spec(self, problem: PlanningProblem, room_id: str):
        """Get room spec by ID."""
        for rs in problem.rooms:
            if rs.room_id == room_id:
                return rs
        raise ValueError(f"Room spec not found for {room_id}")
    
    def solve(self, problem: PlanningProblem) -> SolverResult:
        """Solve the planning problem."""
        start_time = time.time()
        self._cancelled = False
        self._solutions = []
        self._max_solutions = problem.max_solutions
        
        # Build model
        self._build_model(problem)
        
        # Configure solver
        self._solver = cp_model.CpSolver()
        self._solver.parameters.max_time_in_seconds = problem.timeout_seconds
        self._solver.parameters.random_seed = problem.deterministic_seed
        self._solver.parameters.num_search_workers = 8
        self._solver.parameters.log_search_progress = False
        
        # Add solution callback for multiple solutions
        self._solution_callback = _SolutionCollector(self, problem)
        
        # Solve
        status = self._solver.Solve(self._model, self._solution_callback)
        
        total_time = int((time.time() - start_time) * 1000)
        
        # Map OR-Tools status to string
        status_map = {
            cp_model.OPTIMAL: "OPTIMAL",
            cp_model.FEASIBLE: "FEASIBLE",
            cp_model.INFEASIBLE: "INFEASIBLE",
            cp_model.MODEL_INVALID: "MODEL_INVALID",
            cp_model.UNKNOWN: "UNKNOWN",
        }
        status_str = status_map.get(status, "UNKNOWN")
        
        # Determine best solution
        best = None
        if self._solutions:
            best = min(self._solutions, key=lambda s: s.objective_value)
        
        return SolverResult(
            problem=problem,
            solutions=self._solutions,
            best_solution=best,
            status=status_str,
            total_time_ms=total_time,
            solver_provenance={
                "solver": "ortools_cp_sat",
                "version": "9.8+",
                "seed": problem.deterministic_seed,
                "timeout_seconds": problem.timeout_seconds,
                "status_code": status,
            },
        )
    
    def solve_incremental(self, problem: PlanningProblem, 
                          previous: SolverResult) -> SolverResult:
        """Solve incrementally using previous solution as hint."""
        # For CP-SAT, we can add hints from previous solution
        self._build_model(problem)
        
        if previous.best_solution:
            # Add hints for room positions
            for room_id, rect in previous.best_solution.rooms.items():
                if room_id in self._variables:
                    var = self._variables[room_id]
                    self._model.AddHint(var.x, rect.x)
                    self._model.AddHint(var.y, rect.y)
                    self._model.AddHint(var.width, rect.width)
                    self._model.AddHint(var.height, rect.height)
                    if var.orientation:
                        self._model.AddHint(var.orientation, rect.orientation)
        
        return self.solve(problem)
    
    def cancel(self) -> None:
        """Cancel ongoing solve."""
        self._cancelled = True
        if self._solver:
            self._solver.StopSearch()
    
    def _build_model(self, problem: PlanningProblem) -> None:
        """Build CP-SAT model from problem."""
        self._model = cp_model.CpModel()
        self._variables = {}
        
        # Coordinate bounds
        max_coord = problem.footprint.x + problem.footprint.width
        max_coord_y = problem.footprint.y + problem.footprint.height
        
        # Create variables for each room
        for room_spec in problem.rooms:
            var = RoomVariable(
                room_id=room_spec.room_id,
                x=self._model.NewIntVar(
                    problem.footprint.x, max_coord, f"x_{room_spec.room_id}"
                ),
                y=self._model.NewIntVar(
                    problem.footprint.y, max_coord_y, f"y_{room_spec.room_id}"
                ),
                width=self._model.NewIntVar(
                    room_spec.min_width, room_spec.max_width, f"w_{room_spec.room_id}"
                ),
                height=self._model.NewIntVar(
                    room_spec.min_height, room_spec.max_height, f"h_{room_spec.room_id}"
                ),
                orientation=None,
            )
            
            # Orientation variable (0 or 90)
            if room_spec.fixed_orientation is not None:
                var.orientation = self._model.NewConstant(room_spec.fixed_orientation)
            else:
                var.orientation = self._model.NewIntVar(0, 90, f"orient_{room_spec.room_id}")
                # Only allow 0 or 90
                self._model.AddAllowedAssignments([var.orientation], [[0], [90]])
            
            # If pinned, fix all variables
            if room_spec.pinned and room_spec.pinned_rect:
                pinned = room_spec.pinned_rect
                self._model.Add(var.x == pinned.x)
                self._model.Add(var.y == pinned.y)
                self._model.Add(var.width == pinned.width)
                self._model.Add(var.height == pinned.height)
                if var.orientation is not None:
                    self._model.Add(var.orientation == pinned.orientation)
            
            self._variables[room_spec.room_id] = var
        
        # Add constraints
        self._add_footprint_constraints(problem)
        self._add_non_overlap_constraints(problem)
        self._add_adjacency_constraints(problem)
        self._add_shared_wall_constraints(problem)
        self._add_area_constraints(problem)
        self._add_circulation_constraints(problem)
        
        # Add objective
        self._add_objective(problem)
    
    def _add_footprint_constraints(self, problem: PlanningProblem) -> None:
        """Constrain rooms to stay within building footprint."""
        fp = problem.footprint
        for var in self._variables.values():
            # Room must be within footprint
            self._model.Add(var.x >= fp.x)
            self._model.Add(var.y >= fp.y)
            self._model.Add(var.x + var.width <= fp.x + fp.width)
            self._model.Add(var.y + var.height <= fp.y + fp.height)
    
    def _add_non_overlap_constraints(self, problem: PlanningProblem) -> None:
        """Add non-overlap constraints between all room pairs."""
        room_ids = list(self._variables.keys())
        for i, id1 in enumerate(room_ids):
            for id2 in room_ids[i+1:]:
                var1 = self._variables[id1]
                var2 = self._variables[id2]
                
                # Standard non-overlap using reification
                # At least one of: left, right, above, below
                left = self._model.NewBoolVar(f"left_{id1}_{id2}")
                right = self._model.NewBoolVar(f"right_{id1}_{id2}")
                above = self._model.NewBoolVar(f"above_{id1}_{id2}")
                below = self._model.NewBoolVar(f"below_{id1}_{id2}")
                
                self._model.Add(var1.x + var1.width <= var2.x).OnlyEnforceIf(left)
                self._model.Add(var2.x + var2.width <= var1.x).OnlyEnforceIf(right)
                self._model.Add(var1.y + var1.height <= var2.y).OnlyEnforceIf(above)
                self._model.Add(var2.y + var2.height <= var1.y).OnlyEnforceIf(below)
                
                self._model.AddBoolOr([left, right, above, below])
    
    def _add_adjacency_constraints(self, problem: PlanningProblem) -> None:
        """Add adjacency constraints (rooms must touch on specified side)."""
        for room_id1, room_id2, side in problem.adjacencies:
            if room_id1 not in self._variables or room_id2 not in self._variables:
                continue
            
            var1 = self._variables[room_id1]
            var2 = self._variables[room_id2]
            
            if side == "Any":
                # Rooms must touch on at least one side
                # Create boolean variables for each possible adjacency
                lr_adj = self._model.NewBoolVar(f"lr_adj_{room_id1}_{room_id2}")
                tb_adj = self._model.NewBoolVar(f"tb_adj_{room_id1}_{room_id2}")
                
                # Left/right adjacency (room1 left of room2 or room2 left of room1)
                lr1 = self._model.NewBoolVar(f"lr1_{room_id1}_{room_id2}")
                lr2 = self._model.NewBoolVar(f"lr2_{room_id1}_{room_id2}")
                self._model.Add(var1.x + var1.width == var2.x).OnlyEnforceIf(lr1)
                self._model.Add(var2.x + var2.width == var1.x).OnlyEnforceIf(lr2)
                # Vertical overlap for left/right adjacency
                v_ov1 = self._model.NewBoolVar(f"v_ov1_{room_id1}_{room_id2}")
                v_ov2 = self._model.NewBoolVar(f"v_ov2_{room_id1}_{room_id2}")
                self._model.Add(var1.y < var2.y + var2.height).OnlyEnforceIf(v_ov1)
                self._model.Add(var2.y < var1.y + var1.height).OnlyEnforceIf(v_ov2)
                self._model.AddBoolAnd([lr1, v_ov1, v_ov2]).OnlyEnforceIf(lr1)
                self._model.AddBoolAnd([lr2, v_ov1, v_ov2]).OnlyEnforceIf(lr2)
                
                self._model.AddImplication(lr1, lr_adj)
                self._model.AddImplication(lr2, lr_adj)
                
                # Top/bottom adjacency
                tb1 = self._model.NewBoolVar(f"tb1_{room_id1}_{room_id2}")
                tb2 = self._model.NewBoolVar(f"tb2_{room_id1}_{room_id2}")
                self._model.Add(var1.y + var1.height == var2.y).OnlyEnforceIf(tb1)
                self._model.Add(var2.y + var2.height == var1.y).OnlyEnforceIf(tb2)
                # Horizontal overlap for top/bottom adjacency
                h_ov1 = self._model.NewBoolVar(f"h_ov1_{room_id1}_{room_id2}")
                h_ov2 = self._model.NewBoolVar(f"h_ov2_{room_id1}_{room_id2}")
                self._model.Add(var1.x < var2.x + var2.width).OnlyEnforceIf(h_ov1)
                self._model.Add(var2.x < var1.x + var1.width).OnlyEnforceIf(h_ov2)
                self._model.AddBoolAnd([tb1, h_ov1, h_ov2]).OnlyEnforceIf(tb1)
                self._model.AddBoolAnd([tb2, h_ov1, h_ov2]).OnlyEnforceIf(tb2)
                
                self._model.AddImplication(tb1, tb_adj)
                self._model.AddImplication(tb2, tb_adj)
                
                # At least one type of adjacency
                self._model.AddBoolOr([lr_adj, tb_adj])
            else:
                # Specific side adjacency
                if side == "N":  # room1 north of room2
                    self._model.Add(var1.y == var2.y + var2.height)
                    # Horizontal overlap
                    self._model.Add(var1.x < var2.x + var2.width)
                    self._model.Add(var2.x < var1.x + var1.width)
                elif side == "S":  # room1 south of room2
                    self._model.Add(var1.y + var1.height == var2.y)
                    self._model.Add(var1.x < var2.x + var2.width)
                    self._model.Add(var2.x < var1.x + var1.width)
                elif side == "E":  # room1 east of room2
                    self._model.Add(var1.x == var2.x + var2.width)
                    self._model.Add(var1.y < var2.y + var2.height)
                    self._model.Add(var2.y < var1.y + var1.height)
                elif side == "W":  # room1 west of room2
                    self._model.Add(var1.x + var1.width == var2.x)
                    self._model.Add(var1.y < var2.y + var2.height)
                    self._model.Add(var2.y < var1.y + var1.height)
    
    def _add_shared_wall_constraints(self, problem: PlanningProblem) -> None:
        """Add shared wall constraints (rooms must share a full wall segment)."""
        for room_id1, room_id2 in problem.shared_walls:
            if room_id1 not in self._variables or room_id2 not in self._variables:
                continue
            
            var1 = self._variables[room_id1]
            var2 = self._variables[room_id2]
            
            # Shared wall means they touch AND have matching dimensions on shared edge
            # Simplified: just enforce adjacency on some side with full overlap
            touches = self._model.NewBoolVar(f"shared_{room_id1}_{room_id2}")
            
            # Four possible shared wall configurations
            # Horizontal shared wall (var1 above var2)
            h_shared = self._model.NewBoolVar(f"h_shared_{room_id1}_{room_id2}")
            self._model.Add(var1.y + var1.height == var2.y).OnlyEnforceIf(h_shared)
            self._model.Add(var1.x == var2.x).OnlyEnforceIf(h_shared)
            self._model.Add(var1.width == var2.width).OnlyEnforceIf(h_shared)
            
            # Horizontal shared wall (var2 above var1)
            h_shared2 = self._model.NewBoolVar(f"h_shared2_{room_id1}_{room_id2}")
            self._model.Add(var2.y + var2.height == var1.y).OnlyEnforceIf(h_shared2)
            self._model.Add(var1.x == var2.x).OnlyEnforceIf(h_shared2)
            self._model.Add(var1.width == var2.width).OnlyEnforceIf(h_shared2)
            
            # Vertical shared wall (var1 right of var2)
            v_shared = self._model.NewBoolVar(f"v_shared_{room_id1}_{room_id2}")
            self._model.Add(var1.x == var2.x + var2.width).OnlyEnforceIf(v_shared)
            self._model.Add(var1.y == var2.y).OnlyEnforceIf(v_shared)
            self._model.Add(var1.height == var2.height).OnlyEnforceIf(v_shared)
            
            # Vertical shared wall (var2 right of var1)
            v_shared2 = self._model.NewBoolVar(f"v_shared2_{room_id1}_{room_id2}")
            self._model.Add(var2.x == var1.x + var1.width).OnlyEnforceIf(v_shared2)
            self._model.Add(var1.y == var2.y).OnlyEnforceIf(v_shared2)
            self._model.Add(var1.height == var2.height).OnlyEnforceIf(v_shared2)
            
            self._model.AddBoolOr([h_shared, h_shared2, v_shared, v_shared2])
    
    def _add_area_constraints(self, problem: PlanningProblem) -> None:
        """Add area constraints for rooms."""
        for room_spec in problem.rooms:
            if room_spec.room_id not in self._variables:
                continue
            var = self._variables[room_spec.room_id]
            
            # Calculate max possible area for this room
            max_possible_area = room_spec.max_width * room_spec.max_height
            
            if room_spec.min_area:
                # area = width * height >= min_area
                # Use multiplication constraint
                min_area_int = int(room_spec.min_area)
                max_area_int = int(max_possible_area)
                if min_area_int > max_area_int:
                    raise ValueError(f"min_area_int ({min_area_int}) > max_area_int ({max_area_int}) for room {room_spec.room_id}")
                area = self._model.NewIntVar(min_area_int, max_area_int, f"area_{room_spec.room_id}")
                self._model.AddMultiplicationEquality(area, [var.width, var.height])
                self._model.Add(area >= min_area_int)
            
            if room_spec.max_area:
                max_area_int = int(min(room_spec.max_area, max_possible_area))
                area = self._model.NewIntVar(0, max_area_int, f"area_max_{room_spec.room_id}")
                self._model.AddMultiplicationEquality(area, [var.width, var.height])
                self._model.Add(area <= int(room_spec.max_area))
    
    def _add_circulation_constraints(self, problem: PlanningProblem) -> None:
        """Add circulation path constraints."""
        # Simplified: ensure circulation rooms connect required rooms
        for from_id, to_id in problem.circulation_paths:
            if from_id in self._variables and to_id in self._variables:
                # Ensure they're adjacent or connected via circulation space
                # For now, just add soft constraint encouraging adjacency
                pass
    
    def _add_objective(self, problem: PlanningProblem) -> None:
        """Add lexicographic optimization objectives."""
        weights = problem.weights
        obj_terms = []
        
        # Minimize footprint area (encourage compact layout)
        if weights.get("footprint_area", 0) > 0:
            # Sum of room areas
            max_total_area = sum(
                self._get_room_spec(problem, var.room_id).max_width * 
                self._get_room_spec(problem, var.room_id).max_height
                for var in self._variables.values()
            )
            total_area = self._model.NewIntVar(0, max_total_area, "total_area")
            area_terms = []
            for var in self._variables.values():
                room_spec = self._get_room_spec(problem, var.room_id)
                max_area = room_spec.max_width * room_spec.max_height
                area = self._model.NewIntVar(0, max_area, f"area_{var.room_id}")
                self._model.AddMultiplicationEquality(area, [var.width, var.height])
                area_terms.append(area)
            self._model.Add(total_area == sum(area_terms))
            obj_terms.append(total_area * weights["footprint_area"])
        
        # Maximize adjacency satisfaction (soft)
        if weights.get("room_adjacency_satisfaction", 0) > 0:
            # This would need tracking of satisfied adjacencies
            pass
        
        # Minimize wall length (compact rooms)
        if weights.get("wall_length_minimization", 0) > 0:
            max_perimeter = sum(
                2 * (self._get_room_spec(problem, var.room_id).max_width + 
                     self._get_room_spec(problem, var.room_id).max_height)
                for var in self._variables.values()
            )
            total_perimeter = self._model.NewIntVar(0, max_perimeter, "total_perimeter")
            perim_terms = []
            for var in self._variables.values():
                room_spec = self._get_room_spec(problem, var.room_id)
                max_perim = 2 * (room_spec.max_width + room_spec.max_height)
                perim = self._model.NewIntVar(0, max_perim, f"perim_{var.room_id}")
                self._model.Add(perim == 2 * (var.width + var.height))
                perim_terms.append(perim)
            self._model.Add(total_perimeter == sum(perim_terms))
            obj_terms.append(total_perimeter * weights["wall_length_minimization"])
        
        if obj_terms:
            self._model.Minimize(sum(obj_terms))


class _SolutionCollector(cp_model.CpSolverSolutionCallback):
    """Callback to collect multiple solutions during search."""
    
    def __init__(self, solver: ArchitecturalSolver, problem: PlanningProblem):
        super().__init__()
        self._solver = solver
        self._problem = problem
        self._solution_count = 0
    
    def on_solution_callback(self) -> None:
        if self._solver._cancelled or self._solution_count >= self._solver._max_solutions:
            self.StopSearch()
            return
        
        # Extract solution
        rooms = {}
        for room_id, var in self._solver._variables.items():
            rect = RoomVariable(
                room_id=room_id,
                x=self.Value(var.x),
                y=self.Value(var.y),
                width=self.Value(var.width),
                height=self.Value(var.height),
                orientation=self.Value(var.orientation),
            )
            # Convert to Rectangle2D
            from ..core.entities import Rectangle2D
            rooms[room_id] = Rectangle2D(
                x=rect.x, y=rect.y,
                width=rect.width, height=rect.height,
                orientation=rect.orientation,
            )
        
        # Calculate objective value
        obj_value = self.ObjectiveValue()
        
        solution = SolverSolution(
            solution_id=self._solution_count,
            rooms=rooms,
            objective_value=obj_value,
            status="FEASIBLE",
            solve_time_ms=int(self.WallTime() * 1000),
            solver_stats={"branches": self.NumBranches(), "conflicts": self.NumConflicts()},
        )
        
        # Validate
        valid, errors = validate_solution(self._problem, solution)
        if valid:
            self._solver._solutions.append(solution)
            self._solution_count += 1
        else:
            # Invalid solution - continue search
            pass


def create_solver(timeout_seconds: int = 30, seed: int = 42) -> ArchitecturalSolver:
    """Factory to create solver instance."""
    return ArchitecturalSolver(timeout_seconds=timeout_seconds, seed=seed)