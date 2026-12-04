"""Geometry reconstruction from CAS and solver solution."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass

from ..core.entities import CAS, CGS, Rectangle2D, Point2D, Polygon2D
from ..core.cgs import CGSManager, GeometryReconstructor as CGSGeometryReconstructor
from ..core.cas import CASManager
from ..core.hashing import hash_cas, hash_cgs
from .models import PlanningProblem, SolverSolution, build_planning_problem_from_cas
from .solver import ArchitecturalSolver, create_solver


class GeometryPipeline:
    """Complete geometry pipeline: CAS -> Solver -> CGS -> Validation."""
    
    def __init__(self, cas_manager: CASManager | None = None,
                 cgs_manager: CGSManager | None = None,
                 solver: ArchitecturalSolver | None = None):
        self.cas_manager = cas_manager or CASManager()
        self.cgs_manager = cgs_manager or CGSManager()
        self.solver = solver or create_solver()
        self.reconstructor = CGSGeometryReconstructor(self.cas_manager, self.cgs_manager)
    
    def run(self, cas: CAS, pinned_rooms: dict[str, Rectangle2D] | None = None) -> tuple[CGS, SolverSolution]:
        """Run complete geometry pipeline.
        
        Returns (CGS, SolverSolution).
        """
        # Build planning problem
        problem = build_planning_problem_from_cas(cas, pinned_rooms)
        
        # Solve
        solver_result = self.solver.solve(problem)
        
        if not solver_result.best_solution:
            raise RuntimeError(f"Solver failed: {solver_result.status}")
        
        # Convert solver solution to dict format for reconstructor
        solver_solution = {}
        for room_id, rect in solver_result.best_solution.rooms.items():
            solver_solution[room_id] = {
                "x": rect.x,
                "y": rect.y,
                "width": rect.width,
                "height": rect.height,
                "orientation": rect.orientation,
            }
        
        # Reconstruct CGS
        cgs = self.reconstructor.reconstruct(cas, solver_solution)
        
        # Independent verification
        valid, errors = self.reconstructor.independent_verify(cas, cgs)
        if not valid:
            raise RuntimeError(f"CGS verification failed: {errors}")
        
        return cgs, solver_result
    
    def run_incremental(self, cas: CAS, previous_result: SolverSolution,
                        pinned_rooms: dict[str, Rectangle2D] | None = None) -> tuple[CGS, SolverSolution]:
        """Run incremental geometry pipeline using previous solution as hint."""
        problem = build_planning_problem_from_cas(cas, pinned_rooms)
        solver_result = self.solver.solve_incremental(problem, previous_result)
        
        if not solver_result.best_solution:
            raise RuntimeError(f"Incremental solver failed: {solver_result.status}")
        
        solver_solution = {}
        for room_id, rect in solver_result.best_solution.rooms.items():
            solver_solution[room_id] = {
                "x": rect.x,
                "y": rect.y,
                "width": rect.width,
                "height": rect.height,
                "orientation": rect.orientation,
            }
        
        cgs = self.reconstructor.reconstruct(cas, solver_solution)
        valid, errors = self.reconstructor.independent_verify(cas, cgs)
        if not valid:
            raise RuntimeError(f"CGS verification failed: {errors}")
        
        return cgs, solver_result
    
    def verify_cas_cgs_consistency(self, cas: CAS, cgs: CGS) -> tuple[bool, list[str]]:
        """Verify CAS and CGS are consistent."""
        cas_hash = hash_cas(cas)
        cgs_hash = hash_cgs(cgs)
        
        errors = []
        if cgs.cas_hash != cas_hash:
            errors.append(f"CGS references different CAS hash: {cgs.cas_hash} != {cas_hash}")
        
        # Verify geometry reconstruction
        valid, verify_errors = self.reconstructor.independent_verify(cas, cgs)
        if not valid:
            errors.extend(verify_errors)
        
        return len(errors) == 0, errors


def create_geometry_pipeline() -> GeometryPipeline:
    """Factory for geometry pipeline."""
    return GeometryPipeline()