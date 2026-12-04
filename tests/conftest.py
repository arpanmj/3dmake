"""Test configuration and fixtures."""

import sys
from pathlib import Path

# Add src to path
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
from datetime import datetime, timezone
from uuid import uuid4

from ai_architect.core.entities import (
    CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, EntityType,
    OpeningType, RequirementEntity, RequirementType, RequirementClassification,
    ValidationStatus, RevisionStatus
)
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.core.hashing import hash_cas, hash_cgs
from ai_architect.core.serialization import canonical_json_dumps


@pytest.fixture
def sample_point():
    return Point2D(x=1000, y=2000)


@pytest.fixture
def sample_rectangle():
    return Rectangle2D(x=0, y=0, width=10000, height=8000)


@pytest.fixture
def sample_project():
    return ProjectEntity(
        id=str(uuid4()),
        entity_type=EntityType.PROJECT,
        revision_id="test_rev",
        name="Test Project",
        description="A test project",
    )


@pytest.fixture
def sample_building(sample_project):
    return BuildingEntity(
        id=str(uuid4()),
        entity_type=EntityType.BUILDING,
        revision_id="test_rev",
        project_id=sample_project.id,
        name="Test Building",
        footprint=Rectangle2D(x=0, y=0, width=20000, height=15000),
        num_floors=1,
        height_per_floor_mm=3000,
    )


@pytest.fixture
def sample_floor(sample_building):
    return FloorEntity(
        id=str(uuid4()),
        entity_type=EntityType.FLOOR,
        revision_id="test_rev",
        building_id=sample_building.id,
        level=0,
        name="Ground Floor",
        height_mm=3000,
        footprint=Rectangle2D(x=0, y=0, width=20000, height=15000),
    )


@pytest.fixture
def sample_room(sample_floor):
    return RoomEntity(
        id=str(uuid4()),
        entity_type=EntityType.ROOM,
        revision_id="test_rev",
        floor_id=sample_floor.id,
        name="Living Room",
        room_type="living",
        geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000),
        min_area_mm2=12_000_000,
    )


@pytest.fixture
def sample_wall(sample_floor):
    return WallEntity(
        id=str(uuid4()),
        entity_type=EntityType.WALL,
        revision_id="test_rev",
        floor_id=sample_floor.id,
        wall_type="internal",
        start=Point2D(x=1000, y=1000),
        end=Point2D(x=6000, y=1000),
        thickness_mm=200,
        height_mm=3000,
        material="concrete",
    )


@pytest.fixture
def sample_opening(sample_wall):
    return OpeningEntity(
        id=str(uuid4()),
        entity_type=EntityType.OPENING,
        revision_id="test_rev",
        wall_id=sample_wall.id,
        opening_type=OpeningType.DOOR,
        position_along_wall=0.5,
        width_mm=900,
        height_mm=2100,
        sill_height_mm=0,
        swing_direction="left",
        frame_material="wood",
        frame_width_mm=50,
    )


@pytest.fixture
def sample_cas(sample_project, sample_building, sample_floor, sample_room, sample_wall, sample_opening):
    cas = CAS(
        project=sample_project,
        buildings=[sample_building],
        floors=[sample_floor],
        rooms=[sample_room],
        walls=[sample_wall],
        openings=[sample_opening],
    )
    return cas


@pytest.fixture
def sample_cgs():
    return CGS(
        room_polygons=[],
        wall_solids=[],
        wall_faces=[],
        junctions=[],
        opening_geometries=[],
        geometric_relationships=[],
        entity_mappings=[],
    )


@pytest.fixture
def mock_requirement():
    return RequirementEntity(
        id=str(uuid4()),
        entity_type="requirement",
        revision_id="test_rev",
        requirement_type=RequirementType.ROOM,
        classification=RequirementClassification.MANDATORY,
        description="Test room requirement",
        parameters={"room_type": "bedroom", "min_area_mm2": 12_000_000},
        source="user",
        confidence=1.0,
    )


# Test utilities
def assert_valid_rectangle(rect: Rectangle2D):
    """Assert rectangle has valid dimensions."""
    assert rect.width > 0
    assert rect.height > 0
    assert rect.x >= -20_000_000
    assert rect.y >= -20_000_000


def assert_precision_units(value: int):
    """Assert value is in valid precision unit range."""
    assert -20_000_000 <= value <= 20_000_000


# Pytest configuration
def pytest_configure(config):
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "e2e: End-to-end tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "security: Security tests")
    config.addinivalue_line("markers", "performance: Performance tests")