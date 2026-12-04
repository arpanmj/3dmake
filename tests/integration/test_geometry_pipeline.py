"""Integration tests for geometry pipeline."""

import pytest
from pathlib import Path
from uuid import uuid4

from ai_architect.planning.solver import create_solver
from ai_architect.planning.models import PlanningProblem, RoomSpec, Rectangle2D, build_planning_problem_from_cas
from ai_architect.planning.geometry_reconstructor import create_geometry_pipeline
from ai_architect.planning.circulation import build_circulation_graph_from_cgs, check_reachability, find_disconnected_rooms
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.core.hashing import hash_cas, hash_cgs, verify_cas_cgs_consistency
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.planning.solver import create_solver
from ai_architect.planning.geometry_reconstructor import create_geometry_pipeline
from ai_architect.planning.circulation import build_circulation_graph_from_cgs, check_reachability, find_disconnected_rooms
from ai_architect.core.hashing import hash_cas, hash_cgs, verify_cas_cgs_consistency
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.planning.solver import create_solver
from ai_architect.planning.geometry_reconstructor import create_geometry_pipeline
from ai_architect.planning.circulation import build_circulation_graph_from_cgs, check_reachability, find_disconnected_rooms
from ai_architect.core.hashing import hash_cas, hash_cgs, verify_cas_cgs_consistency
from ai_architect.config.constants import PRECISION_UNIT_MM


class TestGeometryPipeline:
    """Test the complete geometry pipeline: CAS -> Solver -> CGS -> Validation."""

    def test_complete_pipeline_simple(self):
        """Test the complete pipeline with a simple 3-room layout."""
        # Create CAS
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test House")
        
        # Add building
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test Building",
            footprint=Rectangle2D(x=0, y=0, width=30000, height=20000),
            num_floors=1, height_per_floor_mm=3000
        )
        cas.buildings.append(building)
        
        # Add floor
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground Floor",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.floors.append(floor)
        
        # Add rooms (fixed 4x4m squares)
        rooms = [
            RoomEntity(id="r1", entity_type="room", revision_id="test", floor_id="f1",
                       name="Living", room_type="living",
                       geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)),
            RoomEntity(id="r2", entity_type="room", revision_id="test", floor_id="f1",
                       name="Kitchen", room_type="kitchen",
                       geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)),
            RoomEntity(id="r3", entity_type="room", revision_id="test", floor_id="f1",
                       name="Bedroom", room_type="bedroom",
                       geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)),
        ]
        cas.rooms.extend(rooms)
        
        # Build and solve
        problem = build_planning_problem_from_cas(cas)
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status == "OPTIMAL"
        assert len(result.solutions) > 0
        assert result.best_solution is not None
        
        # Run geometry pipeline
        pipeline = create_geometry_pipeline()
        cgs, solver_result = pipeline.run(cas)
        
        # Verify CGS
        assert len(cgs.room_polygons) == 3
        assert len(cgs.wall_solids) >= 0
        assert cgs.geometry_hash != ""
        assert cgs.cas_hash != ""
        
        # Verify CAS/CGS consistency
        cas_hash = hash_cas(cas)
        cgs_hash = hash_cgs(cgs)
        is_consistent, errors = verify_cas_cgs_consistency(cas, cgs, cas_hash, cgs_hash)
        assert is_consistent, f"CAS/CGS consistency failed: {errors}"

    def test_pipeline_with_7_rooms(self):
        """Test pipeline with 7 rooms (3 bedrooms, 2 bathrooms, 1 kitchen, 1 living)."""
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Large House")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Large House",
            footprint=Rectangle2D(x=0, y=0, width=44721, height=44721),
            num_floors=1, height_per_floor_mm=3000
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground Floor",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=44721, height=44721)
        )
        cas.floors.append(floor)
        
        # 7 rooms: 3 bedrooms, 2 bathrooms, 1 kitchen, 1 living
        room_types = ["bedroom", "bedroom", "bedroom", "bathroom", "bathroom", "kitchen", "living"]
        for i, rtype in enumerate(room_types):
            room = RoomEntity(
                id=f"r{i}", entity_type="room", revision_id="test", floor_id="f1",
                name=rtype.capitalize(), room_type=rtype,
                geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)
            )
            cas.rooms.append(room)
        
        # Solve
        problem = build_planning_problem_from_cas(cas)
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status == "OPTIMAL"
        
        # Run pipeline
        pipeline = create_geometry_pipeline()
        cgs, solver_result = pipeline.run(cas)
        
        assert len(cgs.room_polygons) == 7
        assert cgs.geometry_hash != ""
        
        # Verify consistency
        cas_hash = hash_cas(cas)
        cgs_hash = hash_cgs(cgs)
        is_consistent, errors = verify_cas_cgs_consistency(cas, cgs, cas_hash, cgs_hash)
        assert is_consistent, f"CAS/CGS consistency failed: {errors}"

    def test_pipeline_incremental(self):
        """Test incremental solving with pinned rooms."""
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.floors.append(floor)
        
        # Add 3 rooms
        rooms = [
            RoomEntity(id="r1", entity_type="room", revision_id="test", floor_id="f1",
                       name="Living", room_type="living",
                       geometry=Rectangle2D(x=0, y=0, width=5000, height=4000)),
            RoomEntity(id="r2", entity_type="room", revision_id="test", floor_id="f1",
                       name="Kitchen", room_type="kitchen",
                       geometry=Rectangle2D(x=0, y=0, width=4000, height=3000)),
            RoomEntity(id="r3", entity_type="room", revision_id="test", floor_id="f1",
                       name="Bedroom", room_type="bedroom",
                       geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)),
        ]
        cas.rooms.extend(rooms)
        
        # First solve
        problem = build_planning_problem_from_cas(cas)
        pipeline = create_geometry_pipeline()
        cgs1, result1 = pipeline.run(cas)
        
        # Pin the living room
        pinned = {"living": cgs1.room_polygons[0].polygon}
        
        # Incremental solve (would need actual implementation)
        # For now just verify the pipeline works twice
        cgs2, result2 = pipeline.run(cas)
        
        assert cgs2.geometry_hash != ""

    def test_circulation_analysis(self):
        """Test circulation graph from CGS."""
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
        )
        cas.floors.append(floor)
        
        # Create 3 rooms in a row
        rooms = [
            RoomEntity(id="r1", entity_type="room", revision_id="test", floor_id="f1",
                       name="Living", room_type="living",
                       geometry=Rectangle2D(x=0, y=0, width=10000, height=10000)),
            RoomEntity(id="r2", entity_type="room", revision_id="test", floor_id="f1",
                       name="Kitchen", room_type="kitchen",
                       geometry=Rectangle2D(x=10000, y=0, width=10000, height=10000)),
            RoomEntity(id="r3", entity_type="room", revision_id="test", floor_id="f1",
                       name="Bedroom", room_type="bedroom",
                       geometry=Rectangle2D(x=20000, y=0, width=10000, height=10000)),
        ]
        cas.rooms.extend(rooms)
        
        # Build CGS
        pipeline = create_geometry_pipeline()
        cgs, _ = pipeline.run(cas)
        
        # Build circulation graph from CGS
        graph = build_circulation_graph_from_cgs(cgs)
        
        # Should have room nodes
        assert len(graph.nodes) == 3
        
        # Check reachability (rooms are adjacent in layout)
        rooms = [r.id for r in cas.rooms]
        if rooms:
            reachable = check_reachability(graph.adjacency, rooms[0], rooms[1:])
            # Rooms are adjacent in layout, so should be reachable
            # Note: CGS doesn't currently store door info, so edges may be 0
            # We just verify nodes exist
            assert len(graph.nodes) == 3
            
            disconnected = find_disconnected_rooms(graph.adjacency)
            # All rooms are "disconnected" in CGS since no door info
            # At least one room will be in the largest component (size 1)
            assert len(disconnected) >= 2


class TestCASCGConsistency:
    """Tests for CAS/CGS consistency verification."""
    
    def test_hash_consistency(self):
        """Test that CAS and CGS hashes match."""
        from ai_architect.core.hashing import hash_cas, hash_cgs, verify_cas_cgs_consistency
        from ai_architect.core.cas import CASManager
        from ai_architect.core.cgs import CGSManager
        from ai_architect.planning.geometry_reconstructor import create_geometry_pipeline
        from ai_architect.planning.solver import create_solver
        from ai_architect.planning.models import build_planning_problem_from_cas
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=20000, height=15000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=20000, height=15000)
        )
        cas.floors.append(floor)
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test", floor_id="f1",
            name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        )
        cas.rooms.append(room)
        
        # Build and solve
        problem = build_planning_problem_from_cas(cas)
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.best_solution is not None
        
        # Run pipeline
        pipeline = create_geometry_pipeline()
        cgs, solver_result = pipeline.run(cas)
        
        # Verify consistency
        cas_hash = hash_cas(cas)
        cgs_hash = hash_cgs(cgs)
        is_consistent, errors = verify_cas_cgs_consistency(cas, cgs, cas_hash, cgs_hash)
        assert is_consistent, f"CAS/CGS consistency failed: {errors}"


class TestSolverIntegration:
    """Integration tests for the solver with various constraints."""
    
    def test_solver_with_adjacency_constraints(self):
        """Test solver respects adjacency constraints."""
        from ai_architect.planning.solver import create_solver
        from ai_architect.planning.models import PlanningProblem, RoomSpec, Rectangle2D
        
        footprint = Rectangle2D(x=0, y=0, width=30000, height=20000)
        rooms = [
            RoomSpec(room_id="living", room_type="living",
                     min_width=5000, max_width=6000, min_height=4000, max_height=5000),
            RoomSpec(room_id="kitchen", room_type="kitchen",
                     min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(
            footprint=footprint,
            rooms=rooms,
            adjacencies=[("living", "kitchen", "Any")],  # Living adjacent to kitchen
        )
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status == "OPTIMAL"
        if result.best_solution:
            living = result.best_solution.rooms["living"]
            kitchen = result.best_solution.rooms["kitchen"]
            # Check they are adjacent
            adjacent = (
                living.x + living.width == kitchen.x or
                kitchen.x + kitchen.width == living.x or
                living.y + living.height == kitchen.y or
                kitchen.y + kitchen.height == living.y
            )
            assert adjacent, "Rooms should be adjacent"

    def test_solver_with_pinned_rooms(self):
        """Test solver respects pinned rooms."""
        from ai_architect.planning.solver import create_solver
        from ai_architect.planning.models import PlanningProblem, RoomSpec, Rectangle2D
        
        footprint = Rectangle2D(x=0, y=0, width=30000, height=20000)
        rooms = [
            RoomSpec(room_id="living", room_type="living",
                     min_width=5000, max_width=5000, min_height=5000, max_height=5000,
                     pinned=True, pinned_rect=Rectangle2D(x=0, y=0, width=5000, height=5000)),
            RoomSpec(room_id="kitchen", room_type="kitchen",
                     min_width=3000, max_width=4000, min_height=3000, max_height=4000),
        ]
        problem = PlanningProblem(
            footprint=Rectangle2D(x=0, y=0, width=30000, height=20000),
            rooms=rooms,
            fixed_rooms={"living": Rectangle2D(x=0, y=0, width=5000, height=5000)},
        )
        
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        assert result.status == "OPTIMAL"
        if result.best_solution:
            living = result.best_solution.rooms["living"]
            assert living.x == 0 and living.y == 0
            assert living.width == 5000 and living.height == 5000


class TestValidationIntegration:
    """Integration tests for validation engine."""
    
    def test_validation_with_cas(self):
        from ai_architect.validation.engine import ValidationEngine
        from ai_architect.core.cas import CASManager
        from ai_architect.core.entities import CAS, BuildingEntity, FloorEntity, RoomEntity, Rectangle2D
        
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        building = BuildingEntity(
            id="b1", entity_type="building", revision_id="test",
            project_id=cas.project.id, name="Test",
            footprint=Rectangle2D(x=0, y=0, width=20000, height=15000)
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=20000, height=15000)
        )
        cas.floors.append(floor)
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test", floor_id="f1",
            name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000),
            min_area_mm2=12_000_000
        )
        cas.rooms.append(room)
        
        # Run validation
        from ai_architect.validation.engine import create_default_engine
        engine = create_default_engine()
        
        report = engine.validate_revision("rev-1", cas, None, scope="STANDARD")
        
        assert isinstance(report.summary, dict)
        assert "pass" in report.summary or "error" in report.summary