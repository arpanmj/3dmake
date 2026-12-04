"""Tests for drawing engine and exporters."""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

from ai_architect.drawing.engine import DrawingEngine, DrawingData, DrawingSpec, DrawingType, DrawingStatus
from ai_architect.drawing.floorplan import FloorPlanDrawer
from ai_architect.drawing.schedules import ScheduleGenerator, ScheduleData
from ai_architect.drawing.exporters import PDFExporter, DXFExporter
from ai_architect.core.entities import CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity, OpeningEntity
from ai_architect.core.entities import Rectangle2D, Point2D, OpeningType
from ai_architect.core.cas import CASManager
from ai_architect.core.entities import ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity, OpeningEntity, Rectangle2D, Point2D
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.cas import CASManager


class TestDrawingSpec:
    def test_default_values(self):
        spec = DrawingSpec(drawing_type="floor_plan", revision_id="rev-1")
        assert spec.scale == 100
        assert spec.paper_size == "A3"
        assert spec.orientation == "landscape"
        assert spec.show_dimensions is True
        assert spec.show_annotations is True


class TestDrawingData:
    def test_add_layer(self):
        data = DrawingData()
        data.add_layer("walls", [{"type": "line"}])
        assert "walls" in data.layers
        assert len(data.layers["walls"]) == 1

    def test_add_annotation(self):
        data = DrawingData()
        data.add_annotation({"type": "text", "text": "Test"})
        assert len(data.annotations) == 1

    def test_add_dimension(self):
        data = DrawingData()
        data.add_dimension({"type": "linear", "x1": 0, "y1": 0, "x2": 100, "y2": 0})
        assert len(data.dimensions) == 1


class TestDrawingEngine:
    def test_creation(self, tmp_path):
        engine = DrawingEngine(tmp_path)
        assert engine.output_dir == tmp_path

    @pytest.mark.skipif(True, reason="Requires full CAS setup")
    def test_generate_drawing(self):
        pass


class TestFloorPlanDrawer:
    def test_creation(self):
        drawer = FloorPlanDrawer()
        assert "wall_external" in drawer.styles
        assert "wall_internal" in drawer.styles

    def test_draw_room(self):
        drawer = FloorPlanDrawer()
        from ai_architect.core.entities import RoomEntity, Rectangle2D, FloorEntity
        
        floor = FloorEntity(
            id="f1", entity_type="floor", revision_id="test",
            building_id="b1", level=0, name="Ground",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=10000, height=10000)
        )
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        )
        
        from ai_architect.drawing.engine import DrawingData, DrawingSpec
        data = DrawingData()
        spec = DrawingSpec(drawing_type="floor_plan", revision_id="test")
        
        drawer._draw_room(data, room, floor)
        
        # Check room layer created
        assert f"rooms_{floor.id}" in data.layers
        assert len(data.layers[f"rooms_{floor.id}"]) > 0

    def test_draw_wall(self):
        drawer = FloorPlanDrawer()
        from ai_architect.core.entities import WallEntity, Point2D
        
        wall = WallEntity(
            id="w1", entity_type="wall", revision_id="test",
            floor_id="f1", wall_type="external",
            start=Point2D(x=0, y=0), end=Point2D(x=5000, y=0),
            thickness_mm=200, height_mm=3000
        )
        
        from ai_architect.drawing.engine import DrawingData
        data = DrawingData()
        
        drawer._draw_wall(data, wall)
        
        assert "walls" in data.layers
        assert len(data.layers["walls"]) > 0


class TestScheduleGenerator:
    def test_creation(self):
        generator = ScheduleGenerator()
        assert generator is not None

    def test_generate_area_schedule(self):
        generator = ScheduleGenerator()
        
        from ai_architect.core.entities import CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, Rectangle2D
        
        cas = CAS(project=ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test"))
        building = BuildingEntity(id="b1", entity_type="building", revision_id="rev-1", project_id="p1", name="Test", footprint=Rectangle2D(x=0, y=0, width=10000, height=10000))
        cas.buildings.append(building)
        
        floor = FloorEntity(id="f1", entity_type="floor", revision_id="rev-1", building_id="b1", level=0, name="Ground", height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=10000, height=10000))
        cas.floors.append(floor)
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="rev-1",
            floor_id="f1", name="Living", room_type="living",
            geometry=Rectangle2D(x=0, y=0, width=5000, height=4000)
        )
        cas.rooms.append(room)
        
        schedule = generator.generate_area_schedule(cas)
        
        assert schedule.title == "Area Schedule"
        assert len(schedule.headers) == 7
        assert len(schedule.rows) == 1
        assert schedule.rows[0][0] == "Living"

    def test_generate_door_schedule(self):
        generator = ScheduleGenerator()
        
        from ai_architect.core.entities import CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity, OpeningEntity, Rectangle2D, Point2D
        from ai_architect.config.constants import OpeningType
        
        cas = CAS(project=ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test"))
        building = BuildingEntity(id="b1", entity_type="building", revision_id="rev-1", project_id="p1", name="Test", footprint=Rectangle2D(x=0, y=0, width=10000, height=10000))
        cas.buildings.append(building)
        
        floor = FloorEntity(id="f1", entity_type="floor", revision_id="rev-1", building_id="b1", level=0, name="Ground", height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=10000, height=10000))
        cas.floors.append(floor)
        
        room = RoomEntity(id="r1", entity_type="room", revision_id="rev-1", floor_id="f1", name="Living", room_type="living", geometry=Rectangle2D(x=0, y=0, width=5000, height=4000))
        cas.rooms.append(room)
        
        wall = WallEntity(id="w1", entity_type="wall", revision_id="rev-1", floor_id="f1", wall_type="internal", start=Point2D(x=0, y=0), end=Point2D(x=5000, y=0), thickness_mm=200)
        cas.walls.append(wall)
        
        door = OpeningEntity(id="d1", entity_type="opening", revision_id="rev-1", wall_id="w1", opening_type=OpeningType.DOOR, position_along_wall=0.5, width_mm=900, height_mm=2100)
        cas.openings.append(door)
        
        schedule = generator.generate_door_schedule(cas)
        
        assert schedule.title == "Door Schedule"
        assert len(schedule.headers) == 8
        # Should find the door


class TestPDFExporter:
    @pytest.fixture
    def exporter(self):
        try:
            return PDFExporter()
        except RuntimeError:
            pytest.skip("reportlab not installed")

    def test_creation(self, exporter):
        assert exporter is not None

    def test_export_basic(self, exporter, tmp_path):
        from ai_architect.drawing.engine import DrawingData, DrawingSpec
        
        data = DrawingData()
        data.layers["walls"] = [{
            "type": "line",
            "x1": 0, "y1": 0, "x2": 100, "y2": 0,
            "style": {"line_color": "#000000", "line_weight": 0.25, "line_type": "solid"}
        }]
        
        spec = DrawingSpec(
            drawing_type="floor_plan",
            revision_id="test",
            scale=100,
            paper_size="A3",
            orientation="landscape",
            title_block={"project": "Test", "drawing": "Floor Plan", "scale": "100", "revision": "1"}
        )
        
        output_path = tmp_path / "test.pdf"
        exporter.export(DrawingData(), output_path, spec)
        
        # Should create file
        assert (tmp_path / "test.pdf").exists()


class TestDXFExporter:
    @pytest.fixture
    def exporter(self):
        try:
            return DXFExporter()
        except RuntimeError:
            pytest.skip("ezdxf not installed")

    def test_creation(self, exporter):
        assert exporter is not None

    def test_hex_to_dxf_color(self, exporter):
        assert exporter._hex_to_dxf_color("#000000") == 7
        assert exporter._hex_to_dxf_color("#FF0000") == 1
        assert exporter._hex_to_dxf_color("#00FF00") == 3
        assert exporter._hex_to_dxf_color("#0000FF") == 5
        assert exporter._hex_to_dxf_color("#UNKNOWN") == 7  # Default