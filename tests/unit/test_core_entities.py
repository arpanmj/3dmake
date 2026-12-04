"""Tests for core entities."""

from __future__ import annotations

import pytest
from uuid import uuid4

from ai_architect.core.entities import (
    CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity,
    WallEntity, OpeningEntity, Rectangle2D, Point2D, EntityType,
    OpeningType, RequirementEntity, RequirementType, RequirementClassification,
    ValidationStatus, RevisionStatus
)
from ai_architect.config.constants import PRECISION_UNIT_MM


class TestPoint2D:
    def test_creation(self):
        point = Point2D(x=1000, y=2000)
        assert point.x == 1000
        assert point.y == 2000

    def test_to_mm(self):
        point = Point2D(x=2000, y=4000)  # 1000mm, 2000mm in precision units
        mm_x, mm_y = point.to_mm()
        assert mm_x == 1000.0
        assert mm_y == 2000.0

    def test_from_mm(self):
        point = Point2D.from_mm(1000.0, 2000.0)
        assert point.x == 2000
        assert point.y == 4000


class TestRectangle2D:
    def test_creation(self):
        rect = Rectangle2D(x=0, y=0, width=10000, height=8000)
        assert rect.x == 0
        assert rect.y == 0
        assert rect.width == 10000
        assert rect.height == 8000
        assert rect.orientation == 0

    def test_orientation_validation(self):
        with pytest.raises(ValueError):
            Rectangle2D(x=0, y=0, width=100, height=100, orientation=45)

    def test_x2_y2_properties(self):
        rect = Rectangle2D(x=1000, y=2000, width=5000, height=3000)
        assert rect.x2 == 6000
        assert rect.y2 == 5000

    def test_to_mm(self):
        rect = Rectangle2D(x=2000, y=4000, width=10000, height=6000)
        x_mm, y_mm, w_mm, h_mm = rect.to_mm()
        assert x_mm == 1000.0
        assert y_mm == 2000.0
        assert w_mm == 5000.0
        assert h_mm == 3000.0

    def test_contains(self):
        outer = Rectangle2D(x=0, y=0, width=10000, height=10000)
        inner = Rectangle2D(x=2000, y=2000, width=3000, height=3000)
        assert outer.contains(inner)

    def test_intersects(self):
        rect1 = Rectangle2D(x=0, y=0, width=5000, height=5000)
        rect2 = Rectangle2D(x=3000, y=3000, width=5000, height=5000)
        rect3 = Rectangle2D(x=10000, y=10000, width=5000, height=5000)
        assert rect1.intersects(rect2)
        assert not rect1.intersects(rect3)


class TestPolygon2D:
    def test_creation(self):
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=10000),
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        assert len(poly.points) == 4

    def test_is_valid(self):
        # Valid square
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=10000),
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        assert poly.is_valid()

        # Invalid - duplicate points
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=0),  # Duplicate
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        assert not poly.is_valid()


class TestProjectEntity:
    def test_creation(self):
        project = ProjectEntity(
            id="test-id",
            entity_type=EntityType.PROJECT,
            revision_id="rev-1",
            name="Test Project",
        )
        assert project.id == "test-id"
        assert project.name == "Test Project"
        assert project.entity_type == EntityType.PROJECT


class TestBuildingEntity:
    def test_creation(self, sample_project):
        building = BuildingEntity(
            id="b1",
            entity_type=EntityType.BUILDING,
            revision_id="rev-1",
            project_id=sample_project.id,
            name="Test Building",
            footprint=Rectangle2D(x=0, y=0, width=20000, height=15000),
            num_floors=2,
        )
        assert building.id == "b1"
        assert building.project_id == sample_project.id
        assert building.num_floors == 2


class TestFloorEntity:
    def test_creation(self, sample_building):
        floor = FloorEntity(
            id="f1",
            entity_type=EntityType.FLOOR,
            revision_id="rev-1",
            building_id=sample_building.id,
            level=0,
            name="Ground Floor",
            height_mm=3000,
            footprint=Rectangle2D(x=0, y=0, width=20000, height=15000),
        )
        assert floor.level == 0
        assert floor.height_mm == 3000


class TestRoomEntity:
    def test_creation(self, sample_floor):
        room = RoomEntity(
            id="r1",
            entity_type=EntityType.ROOM,
            revision_id="rev-1",
            floor_id=sample_floor.id,
            name="Living Room",
            room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000),
            min_area_mm2=12_000_000,
        )
        assert room.room_type == "living"
        assert room.min_area_mm2 == 12_000_000
        assert room.geometry.width == 5000


class TestWallEntity:
    def test_creation(self, sample_floor):
        wall = WallEntity(
            id="w1",
            entity_type=EntityType.WALL,
            revision_id="rev-1",
            floor_id=sample_floor.id,
            wall_type="external",
            start=Point2D(x=0, y=0),
            end=Point2D(x=10000, y=0),
            thickness_mm=200,
            height_mm=3000,
        )
        assert wall.thickness_mm == 200
        assert wall.length_units == 10000

    def test_orientation(self, sample_floor):
        # Horizontal wall
        wall_h = WallEntity(
            id="w1", entity_type=EntityType.WALL, revision_id="rev-1",
            floor_id=sample_floor.id,
            start=Point2D(x=0, y=0), end=Point2D(x=10000, y=0)
        )
        assert wall_h.orientation == 0

        # Vertical wall
        wall_v = WallEntity(
            id="w2", entity_type=EntityType.WALL, revision_id="rev-1",
            floor_id=sample_floor.id,
            start=Point2D(x=5000, y=0), end=Point2D(x=5000, y=10000)
        )
        assert wall_v.orientation == 90


class TestOpeningEntity:
    def test_creation(self):
        wall_id = "wall-1"
        opening = OpeningEntity(
            id="o1",
            entity_type=EntityType.OPENING,
            revision_id="rev-1",
            wall_id=wall_id,
            opening_type=OpeningType.DOOR,
            position_along_wall=0.5,
            width_mm=900,
            height_mm=2100,
        )
        assert opening.opening_type == OpeningType.DOOR
        assert opening.position_along_wall == 0.5


class TestRequirementEntity:
    def test_creation(self):
        req = RequirementEntity(
            id="req-1",
            entity_type="requirement",
            revision_id="rev-1",
            requirement_type=RequirementType.ROOM,
            classification=RequirementClassification.MANDATORY,
            description="Test room",
            parameters={"room_type": "bedroom"},
            source="user",
            confidence=1.0,
        )
        assert req.requirement_type == RequirementType.ROOM
        assert req.classification == RequirementClassification.MANDATORY


class TestCAS:
    def test_creation(self):
        from ai_architect.core.entities import ProjectEntity
        project = ProjectEntity(
            id="p1", entity_type=EntityType.PROJECT, revision_id="rev-1", name="Test"
        )
        cas = CAS(project=project)
        assert cas.project.id == "p1"

    def test_get_entity(self):
        from ai_architect.core.entities import ProjectEntity, BuildingEntity
        project = ProjectEntity(id="p1", entity_type=EntityType.PROJECT, revision_id="rev-1", name="Test")
        building = BuildingEntity(
            id="b1", entity_type=EntityType.BUILDING, revision_id="rev-1",
            project_id="p1", name="Building", footprint=Rectangle2D(x=0, y=0, width=100, height=100)
        )
        cas = CAS(project=project, buildings=[building])
        assert cas.get_entity("p1") == project
        assert cas.get_entity("b1") == building
        assert cas.get_entity("nonexistent") is None

    def test_get_entities_by_type(self):
        from ai_architect.core.entities import ProjectEntity, BuildingEntity, RoomEntity
        project = ProjectEntity(id="p1", entity_type=EntityType.PROJECT, revision_id="rev-1", name="Test")
        building = BuildingEntity(id="b1", entity_type=EntityType.BUILDING, revision_id="rev-1", project_id="p1", name="B", footprint=Rectangle2D(x=0, y=0, width=100, height=100))
        room = RoomEntity(id="r1", entity_type=EntityType.ROOM, revision_id="rev-1", floor_id="f1", name="Room", room_type="living", geometry=Rectangle2D(x=0, y=0, width=100, height=100))
        cas = CAS(project=project, buildings=[building], rooms=[room])
        assert len(cas.get_entities_by_type(EntityType.BUILDING)) == 1
        assert len(cas.get_entities_by_type(EntityType.ROOM)) == 1

    def test_validate_references(self):
        from ai_architect.core.entities import ProjectEntity, BuildingEntity, RoomEntity, FloorEntity
        project = ProjectEntity(id="p1", entity_type=EntityType.PROJECT, revision_id="rev-1", name="Test")
        building = BuildingEntity(id="b1", entity_type=EntityType.BUILDING, revision_id="rev-1", project_id="p1", name="B", footprint=Rectangle2D(x=0, y=0, width=100, height=100))
        floor = FloorEntity(id="f1", entity_type=EntityType.FLOOR, revision_id="rev-1", building_id="b1", level=0, name="F", height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=100, height=100))
        room = RoomEntity(id="r1", entity_type=EntityType.ROOM, revision_id="rev-1", floor_id="f1", name="Room", room_type="living", geometry=Rectangle2D(x=0, y=0, width=10, height=10))
        cas = CAS(project=project, buildings=[building], floors=[floor], rooms=[room])
        errors = cas.validate_references()
        assert len(errors) == 0

        # Test invalid reference
        room2 = RoomEntity(id="r2", entity_type=EntityType.ROOM, revision_id="rev-1", floor_id="nonexistent", name="Room2", room_type="bedroom", geometry=Rectangle2D(x=0, y=0, width=10, height=10))
        cas2 = CAS(project=project, buildings=[building], floors=[floor], rooms=[room2])
        errors = cas2.validate_references()
        assert len(errors) > 0


class TestCGS:
    def test_creation(self):
        cgs = CGS()
        assert cgs.cgs_version == 1

    def test_entity_mapping(self):
        cgs = CGS()
        cgs.entity_mappings.append(
            type('obj', (), {'cas_entity_id': 'e1', 'cas_entity_type': 'room', 'cgs_entity_ids': ['g1']})()
        )
        cgs.entity_mappings.append(
            type('obj', (), {'cas_entity_id': 'e2', 'cas_entity_type': 'wall', 'cgs_entity_ids': ['g2']})()
        )
        # This is a simplified test - actual implementation would use the CGSManager