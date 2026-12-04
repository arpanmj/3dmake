"""Tests for the planning constraint solver."""

import pytest
from ai_architect.planning.solver import create_solver, ArchitecturalSolver, _SolutionCollector
from ai_architect.planning.models import (
    PlanningProblem, RoomSpec, Rectangle2D, build_planning_problem_from_cas,
    room_spec_from_entity, validate_solution, rectangles_overlap, rectangle_in_footprint
)
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    Rectangle2D, Point2D, generate_id
)
from ai_architect.core.cas import CASManager
from ai_architect.config.constants import PRECISION_UNIT_MM
from ortools.sat.python import cp_model


class TestPlanningProblem:
    def test_create_problem(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=15000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=4000, max_width=6000, min_height=4000, max_height=6000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        assert problem.footprint.width == 20000
        assert len(problem.rooms) == 2

    def test_build_from_cas(self):
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = cas.buildings[0] if cas.buildings else None
        if not building:
            building = BuildingEntity(
                id="b1", entity_type="building", revision_id="test",
                project_id=cas.project.id, name="Test",
                footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
            )
            cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id=building.id, level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.floors.append(floor)
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=0, y=0, width=6000, height=5000)
        )
        cas.rooms.append(room)
        
        problem = build_planning_problem_from_cas(cas)
        assert problem.footprint.width == 30000
        assert len(problem.rooms) == 1


class TestRoomSpec:
    def test_from_entity(self):
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id="f1", name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000),
            min_area_mm2=12_000_000,
            max_area_mm2=20_000_000,
            required_orientation=90,
        )
        spec = room_spec_from_entity(room)
        assert spec.room_id == "r1"
        assert spec.min_width == 5000
        assert spec.max_width == 5000
        assert spec.fixed_orientation == 90
        assert spec.min_area == 12_000_000 // (PRECISION_UNIT_MM * PRECISION_UNIT_MM)


class TestSolver:
    def test_solve_simple_problem(self):
        footprint = Rectangle2D(x=0, y=0, width=30000, height=20000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=6000, min_height=4000, max_height=5000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=4000, min_height=3000, max_height=4000),
            RoomSpec(room_id="r3", room_type="bedroom", min_width=4000, max_width=5000, min_height=4000, max_height=4000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status in ["OPTIMAL", "FEASIBLE"]
        assert len(result.solutions) > 0
        if result.best_solution:
            assert len(result.best_solution.rooms) == 3

    def test_solve_with_adjacency(self):
        footprint = Rectangle2D(x=0, y=0, width=30000, height=20000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=6000, min_height=4000, max_height=5000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(
            footprint=footprint,
            rooms=rooms,
            adjacencies=[("r1", "r2", "Any")],  # Living adjacent to kitchen
        )
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status in ["OPTIMAL", "FEASIBLE"]
        if result.best_solution:
            # Check adjacency satisfied
            r1 = result.best_solution.rooms["r1"]
            r2 = result.best_solution.rooms["r2"]
            # Should be adjacent
            assert (r1.x + r1.width == r2.x or r2.x + r2.width == r1.x or
                    r1.y + r1.height == r2.y or r2.y + r2.height == r1.y)

    def test_solve_with_shared_wall(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=10000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=5000, min_height=5000, max_height=5000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=5000, max_width=5000, min_height=5000, max_height=5000),
        ]
        problem = PlanningProblem(
            footprint=footprint,
            rooms=rooms,
            shared_walls=[("r1", "r2")],
        )
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status in ["OPTIMAL", "FEASIBLE"]
        if result.best_solution:
            r1 = result.best_solution.rooms["r1"]
            r2 = result.best_solution.rooms["r2"]
            # Should share a full wall
            shares_wall = (
                (r1.x + r1.width == r2.x and r1.y == r2.y and r1.height == r2.height) or
                (r2.x + r2.width == r1.x and r2.y == r1.y and r2.height == r1.height) or
                (r1.y + r1.height == r2.y and r1.x == r2.x and r1.width == r2.width) or
                (r2.y + r2.height == r1.y and r2.x == r1.x and r2.width == r1.width)
            )
            assert shares_wall

    def test_solve_with_pinned_room(self):
        footprint = Rectangle2D(x=0, y=0, width=30000, height=20000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=5000, min_height=5000, max_height=5000, pinned=True, pinned_rect=Rectangle2D(x=0, y=0, width=5000, height=5000)),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=4000, max_width=6000, min_height=4000, max_height=6000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms, fixed_rooms={"r1": Rectangle2D(x=0, y=0, width=5000, height=5000)})
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status in ["OPTIMAL", "FEASIBLE"]
        if result.best_solution:
            r1 = result.best_solution.rooms["r1"]
            assert r1.x == 0 and r1.y == 0 and r1.width == 5000 and r1.height == 5000

    def test_solve_infeasible(self):
        # Footprint too small for rooms
        footprint = Rectangle2D(x=0, y=0, width=5000, height=5000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=6000, max_width=6000, min_height=6000, max_height=6000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        solver = create_solver(timeout_seconds=10)
        result = solver.solve(problem)
        
        assert result.status == "INFEASIBLE"

    def test_solve_deterministic(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=15000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=4000, max_width=6000, min_height=4000, max_height=6000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=5000, min_height=3000, max_height=5000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        solver1 = create_solver(timeout_seconds=10, seed=42)
        result1 = solver1.solve(problem)
        
        solver2 = create_solver(timeout_seconds=10, seed=42)
        result2 = solver2.solve(problem)
        
        # With same seed, should get same result
        if result1.best_solution and result2.best_solution:
            for rid in result1.best_solution.rooms:
                r1 = result1.best_solution.rooms[rid]
                r2 = result2.best_solution.rooms[rid]
                assert r1.x == r2.x
                assert r1.y == r2.y
                assert r1.width == r2.width
                assert r1.height == r2.height


class TestSolutionValidation:
    def test_validate_solution_valid(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=10000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=6000, min_height=4000, max_height=5000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        from ai_architect.planning.models import SolverSolution
        solution = SolverSolution(
            solution_id=0,
            rooms={
                "r1": Rectangle2D(x=0, y=0, width=5000, height=5000),
                "r2": Rectangle2D(x=5000, y=0, width=4000, height=4000),
            },
            objective_value=0,
            status="FEASIBLE",
            solve_time_ms=100,
        )
        
        is_valid, errors = validate_solution(problem, solution)
        assert is_valid
        assert len(errors) == 0

    def test_validate_solution_overlap(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=10000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=6000, min_height=4000, max_height=5000),
            RoomSpec(room_id="r2", room_type="kitchen", min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        from ai_architect.planning.models import SolverSolution
        solution = SolverSolution(
            solution_id=0,
            rooms={
                "r1": Rectangle2D(x=0, y=0, width=5000, height=5000),
                "r2": Rectangle2D(x=4000, y=0, width=4000, height=4000),  # Overlaps with r1
            },
            objective_value=0,
            status="FEASIBLE",
            solve_time_ms=100,
        )
        
        is_valid, errors = validate_solution(problem, solution)
        assert not is_valid
        assert any("overlap" in e.lower() for e in errors)

    def test_validate_solution_outside_footprint(self):
        footprint = Rectangle2D(x=0, y=0, width=20000, height=10000)
        rooms = [
            RoomSpec(room_id="r1", room_type="living", min_width=5000, max_width=6000, min_height=4000, max_height=5000),
        ]
        problem = PlanningProblem(footprint=footprint, rooms=rooms)
        
        from ai_architect.planning.models import SolverSolution
        solution = SolverSolution(
            solution_id=0,
            rooms={
                "r1": Rectangle2D(x=-1000, y=0, width=5000, height=5000),  # Outside footprint
            },
            objective_value=0,
            status="FEASIBLE",
            solve_time_ms=100,
        )
        
        is_valid, errors = validate_solution(problem, solution)
        assert not is_valid
        assert any("outside footprint" in e.lower() for e in errors)


class TestRectanglesOverlap:
    def test_overlap(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=50, y=50, width=100, height=100)
        assert rectangles_overlap(r1, r2)

    def test_no_overlap_touching(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=100, y=0, width=100, height=100)
        assert not rectangles_overlap(r1, r2)  # Touching but not overlapping

    def test_no_overlap_separated(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=300, y=300, width=100, height=100)
        assert not rectangles_overlap(r1, r2)


class TestRectangleInFootprint:
    def test_inside(self):
        rect = Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        footprint = Rectangle2D(x=0, y=0, width=20000, height=20000)
        assert rectangle_in_footprint(rect, footprint)

    def test_outside_left(self):
        rect = Rectangle2D(x=-1000, y=1000, width=5000, height=4000)
        footprint = Rectangle2D(x=0, y=0, width=20000, height=20000)
        assert not rectangle_in_footprint(rect, footprint)

    def test_outside_right(self):
        rect = Rectangle2D(x=18000, y=1000, width=5000, height=4000)
        footprint = Rectangle2D(x=0, y=0, width=20000, height=20000)
        assert not rectangle_in_footprint(rect, footprint)


class TestRoomsAdjacent:
    def test_adjacent_any(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=100, y=0, width=100, height=100)
        assert rooms_adjacent(r1, r2, "Any")

    def test_adjacent_north(self):
        r1 = Rectangle2D(x=0, y=100, width=100, height=100)  # North of r2
        r2 = Rectangle2D(x=0, y=0, width=100, height=100)
        assert rooms_adjacent(r1, r2, "N")
        assert not rooms_adjacent(r2, r1, "N")  # r2 is south of r1

    def test_adjacent_south(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=0, y=100, width=100, height=100)
        assert rooms_adjacent(r1, r2, "S")

    def test_adjacent_east(self):
        r1 = Rectangle2D(x=100, y=0, width=100, height=100)  # East of r2
        r2 = Rectangle2D(x=0, y=0, width=100, height=100)
        assert rooms_adjacent(r1, r2, "E")

    def test_adjacent_west(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=100, y=0, width=100, height=100)
        assert rooms_adjacent(r1, r2, "W")

    def test_not_adjacent(self):
        r1 = Rectangle2D(x=0, y=0, width=100, height=100)
        r2 = Rectangle2D(x=200, y=200, width=100, height=100)
        assert not rooms_adjacent(r1, r2, "Any")


class TestIntervalsOverlap:
    def test_overlap(self):
        assert intervals_overlap(0, 100, 50, 100)
        assert intervals_overlap(0, 100, 0, 100)

    def test_no_overlap(self):
        assert not intervals_overlap(0, 100, 100, 100)
        assert not intervals_overlap(0, 50, 60, 100)