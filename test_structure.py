#!/usr/bin/env python3
"""Test script to verify project structure and imports."""

import sys
from pathlib import Path

# Add src to path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))


def test_imports():
    """Test that all modules can be imported."""
    print("Testing imports...")
    
    # Core modules
    from ai_architect.config import constants, settings, paths
    print("✓ config modules")
    
    from ai_architect.core import entities, hashing, serialization, geometry, validation, cas, cgs
    print("✓ core modules")
    
    from ai_architect.requirements import models, manager, validator, extractor
    print("✓ requirements modules")
    
    from ai_architect.planning import models, solver, geometry_reconstructor, circulation
    print("✓ planning modules")
    
    from ai_architect.editing import commands, changeset, modes, dependency, history
    print("✓ editing modules")
    
    from ai_architect.validation import engine, rules, reporters, approval
    print("✓ validation modules")
    
    from ai_architect.persistence import database, repository, manifest, backup, recovery
    print("✓ persistence modules")
    
    from ai_architect.cad import adapter, models, sync, verification
    print("✓ cad modules")
    
    from ai_architect.drawing import engine, floorplan, schedules, exporters, annotations
    print("✓ drawing modules")
    
    from ai_architect.visualization import prompts, providers, provenance
    print("✓ visualization modules")
    
    from ai_architect.assets import manager, validator, provenance
    print("✓ assets modules")
    
    from ai_architect.regulatory import rules, nepal, checker
    print("✓ regulatory modules")
    
    from ai_architect.ai import providers, privacy, proposal, mock
    print("✓ ai modules")
    
    from ai_architect.security import threat_model, validators, isolation
    print("✓ security modules")
    
    from ai_architect.ui import (main_window, floorplan_editor, viewport_3d, properties_panel,
                                  requirements_editor, ai_assistant, validation_panel,
                                  revision_history, job_manager, export_manager, settings_dialog)
    print("✓ ui modules")
    
    print("\nAll imports successful!")


def test_basic_functionality():
    """Test basic functionality."""
    print("\nTesting basic functionality...")
    
    from ai_architect.config.constants import mm_to_units, units_to_mm, PRECISION_UNIT_MM
    
    # Test coordinate conversion
    assert mm_to_units(1000) == 2000  # 1000mm = 2000 units
    assert units_to_mm(2000) == 1000.0
    print("✓ Coordinate conversion")
    
    from ai_architect.core.entities import Point2D, Rectangle2D, RoomEntity, generate_id
    
    # Test entity creation
    point = Point2D(x=1000, y=2000)
    assert point.to_mm() == (500.0, 1000.0)
    print("✓ Point2D")
    
    rect = Rectangle2D(x=0, y=0, width=1000, height=2000)
    assert rect.x2 == 1000
    assert rect.y2 == 2000
    print("✓ Rectangle2D")
    
    # Test ID generation
    id1 = generate_id()
    id2 = generate_id()
    assert id1 != id2
    assert len(id1) == 36  # UUID format
    print("✓ ID generation")
    
    # Test CAS creation
    from ai_architect.core.cas import CASManager
    cas_manager = CASManager()
    cas = cas_manager.create_new_project("Test Project")
    assert cas.project.name == "Test Project"
    print("✓ CAS creation")
    
    # Test CGS creation
    from ai_architect.core.cgs import CGSManager
    cgs_manager = CGSManager()
    cgs = cgs_manager.create_empty()
    assert cgs.cgs_version == 1
    print("✓ CGS creation")
    
    # Test hashing
    from ai_architect.core.hashing import hash_cas, hash_cgs
    cas_hash = hash_cas(cas)
    cgs_hash = hash_cgs(cgs)
    assert len(cas_hash) == 64  # SHA-256 hex
    assert len(cgs_hash) == 64
    print("✓ Hashing")
    
    # Test serialization
    from ai_architect.core.serialization import canonical_json_dumps
    json_str = canonical_json_dumps({"b": 1, "a": 2})
    assert json_str == '{"a":2,"b":1}'  # Sorted keys
    print("✓ Canonical JSON")
    
    print("\nBasic functionality tests passed!")


def test_planning():
    """Test planning modules."""
    print("\nTesting planning modules...")
    
    from ai_architect.planning.models import PlanningProblem, RoomSpec, Rectangle2D
    from ai_architect.config.constants import PRECISION_UNIT_MM
    
    # Create planning problem
    footprint = Rectangle2D(x=0, y=0, width=20000, height=15000)  # 10m x 7.5m
    
    rooms = [
        RoomSpec(room_id="living", room_type="living", 
                 min_width=3000, max_width=6000, min_height=3000, max_height=6000),
        RoomSpec(room_id="kitchen", room_type="kitchen",
                 min_width=2000, max_width=4000, min_height=2000, max_height=4000),
        RoomSpec(room_id="bedroom", room_type="bedroom",
                 min_width=3000, max_width=5000, min_height=3000, max_height=5000),
    ]
    
    problem = PlanningProblem(footprint=footprint, rooms=rooms)
    assert len(problem.rooms) == 3
    print("✓ Planning problem creation")
    
    # Test room spec from entity
    from ai_architect.planning.models import room_spec_from_entity
    from ai_architect.core.entities import RoomEntity, Rectangle2D
    
    room_entity = RoomEntity(
        id="test_room",
        entity_type="room",
        revision_id="rev1",
        floor_id="floor1",
        name="Test Room",
        room_type="bedroom",
        geometry=Rectangle2D(x=1000, y=1000, width=4000, height=4000),
    )
    
    spec = room_spec_from_entity(room_entity)
    assert spec.room_id == "test_room"
    assert spec.min_width == 4000
    print("✓ Room spec from entity")
    
    print("\nPlanning tests passed!")


def main():
    """Run all tests."""
    print("=" * 60)
    print("AI Architect - Structure Tests")
    print("=" * 60)
    
    try:
        test_imports()
        test_basic_functionality()
        test_planning()
        
        print("\n" + "=" * 60)
        print("ALL TESTS PASSED!")
        print("=" * 60)
        return 0
    except Exception as e:
        print(f"\nTEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())