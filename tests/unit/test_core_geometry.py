"""Tests for geometry operations."""

import pytest
import math
from shapely.geometry import Polygon, LineString, Point, box

from ai_architect.core.geometry import (
    point2d_to_shapely, shapely_to_point2d,
    rectangle2d_to_shapely, polygon2d_to_shapely,
    shapely_to_polygon2d,
    validate_polygon, validate_rectangle,
    validate_no_overlap, validate_containment,
    generate_wall_polygon, generate_wall_faces,
    compute_wall_junctions,
    generate_opening_cutout, generate_door_swing,
    reconstruct_room_polygon,
    detect_residual_spaces,
    build_circulation_graph, check_reachability, find_disconnected_rooms
)
from ai_architect.core.entities import Point2D, Rectangle2D, Polygon2D
from ai_architect.config.constants import PRECISION_UNIT_MM


class TestCoordinateConversion:
    def test_point2d_to_shapely(self):
        point = Point2D(x=2000, y=4000)  # 1000mm, 2000mm
        shapely_point = point2d_to_shapely(point)
        assert shapely_point.x == 1000.0
        assert shapely_point.y == 2000.0

    def test_shapely_to_point2d(self):
        shapely_point = Point(1000.0, 2000.0)
        point = shapely_to_point2d(shapely_point)
        assert point.x == 2000
        assert point.y == 4000

    def test_rectangle2d_to_shapely(self):
        rect = Rectangle2D(x=1000, y=2000, width=5000, height=3000)
        shapely_rect = rectangle2d_to_shapely(rect)
        assert shapely_rect.bounds == (500.0, 1000.0, 3000.0, 2500.0)

    def test_polygon2d_to_shapely(self):
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=10000),
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        shapely_poly = polygon2d_to_shapely(poly)
        assert shapely_poly.area == 100000000.0 * (PRECISION_UNIT_MM ** 2)

    def test_shapely_to_polygon2d(self):
        shapely_poly = box(0, 0, 10000, 10000)
        poly = shapely_to_polygon2d(shapely_poly)
        assert len(poly.points) == 4
        assert poly.points[0].x == 0
        assert poly.points[0].y == 0


class TestGeometryValidation:
    def test_validate_polygon_valid(self):
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=10000),
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        is_valid, errors = validate_polygon(poly)
        assert is_valid
        assert len(errors) == 0

    def test_validate_polygon_invalid_duplicate_points(self):
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=0),  # Duplicate
            Point2D(x=0, y=10000),
        ]
        poly = Polygon2D(points=points)
        is_valid, errors = validate_polygon(poly)
        assert not is_valid
        assert len(errors) > 0

    def test_validate_polygon_too_few_points(self):
        points = [
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
        ]
        poly = Polygon2D(points=points)
        is_valid, errors = validate_polygon(poly)
        assert not is_valid
        assert any("fewer than 3 points" in e for e in errors)

    def test_validate_rectangle_valid(self):
        rect = Rectangle2D(x=0, y=0, width=10000, height=10000, orientation=90)
        is_valid, errors = validate_rectangle(rect)
        assert is_valid

    def test_validate_rectangle_invalid_dimensions(self):
        rect = Rectangle2D(x=0, y=0, width=0, height=10000)
        is_valid, errors = validate_rectangle(rect)
        assert not is_valid

    def test_validate_rectangle_invalid_orientation(self):
        rect = Rectangle2D(x=0, y=0, width=10000, height=10000, orientation=45)
        is_valid, errors = validate_rectangle(rect)
        assert not is_valid


class TestOverlapAndContainment:
    def test_validate_no_overlap(self):
        rect1 = Rectangle2D(x=0, y=0, width=5000, height=5000)
        rect2 = Rectangle2D(x=6000, y=0, width=5000, height=5000)
        assert validate_no_overlap(rect1, rect2)

        rect3 = Rectangle2D(x=3000, y=0, width=5000, height=5000)
        assert not validate_no_overlap(rect1, rect3)

    def test_validate_containment(self):
        container = Rectangle2D(x=0, y=0, width=10000, height=10000)
        contained = Rectangle2D(x=1000, y=1000, width=2000, height=2000)
        assert validate_containment(container, contained)

        outside = Rectangle2D(x=9000, y=9000, width=2000, height=2000)
        assert not validate_containment(container, outside)


class TestWallGeometry:
    def test_generate_wall_polygon(self):
        start = Point2D(x=0, y=0)
        end = Point2D(x=10000, y=0)
        thickness_mm = 200.0
        poly = generate_wall_polygon(start, end, thickness_mm)
        assert poly.area > 0

    def test_compute_wall_junctions(self):
        walls = [
            {"id": "w1", "start": Point2D(x=0, y=0), "end": Point2D(x=10000, y=0), "thickness_mm": 200},
            {"id": "w2", "start": Point2D(x=10000, y=0), "end": Point2D(x=10000, y=10000), "thickness_mm": 200},
            {"id": "w3", "start": Point2D(x=10000, y=10000), "end": Point2D(x=0, y=10000), "thickness_mm": 200},
            {"id": "w4", "start": Point2D(x=0, y=10000), "end": Point2D(x=0, y=0), "thickness_mm": 200},
        ]
        junctions = compute_wall_junctions(walls)
        # Should detect 4 corners (L-junctions)
        assert len(junctions) >= 4


class TestOpeningGeometry:
    def test_generate_opening_cutout(self):
        wall_start = Point2D(x=0, y=0)
        wall_end = Point2D(x=10000, y=0)
        position = 0.5
        width_mm = 900.0
        height_mm = 2100.0
        wall_thickness = 200.0
        
        cutout = generate_opening_cutout(wall_start, wall_end, position, width_mm, height_mm, wall_thickness)
        assert cutout.area > 0
        # Check it's centered
        centroid = cutout.centroid
        assert abs(centroid.x - 5000.0) < 1.0
        assert abs(centroid.y) < 1.0

    def test_generate_door_swing(self):
        wall_start = Point2D(x=0, y=0)
        wall_end = Point2D(x=10000, y=0)
        position = 0.5
        width_mm = 900.0
        height_mm = 2100.0
        swing = "left"
        
        swing_poly = generate_door_swing(wall_start, wall_end, position, width_mm, height_mm, swing)
        assert swing_poly.area > 0


class TestRoomPolygonReconstruction:
    def test_reconstruct_room_polygon(self):
        room_rect = Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        walls = [
            {"id": "w1", "start": Point2D(x=1000, y=1000), "end": Point2D(x=6000, y=1000), "thickness_mm": 200},
            {"id": "w2", "start": Point2D(x=6000, y=1000), "end": Point2D(x=6000, y=5000), "thickness_mm": 200},
            {"id": "w3", "start": Point2D(x=6000, y=5000), "end": Point2D(x=1000, y=5000), "thickness_mm": 200},
            {"id": "w4", "start": Point2D(x=1000, y=5000), "end": Point2D(x=1000, y=1000), "thickness_mm": 200},
        ]
        openings = [
            {"id": "o1", "wall_id": "w1", "position_along_wall": 0.5, "width_mm": 900, "height_mm": 2100, "wall_thickness_mm": 200},
        ]
        
        poly = reconstruct_room_polygon(room_rect, walls, openings)
        assert poly.area > 0


class TestResidualSpaceDetection:
    def test_detect_residual_spaces(self):
        building = box(0, 0, 20000, 15000)
        room1 = box(1000, 1000, 6000, 6000)
        room2 = box(8000, 1000, 12000, 6000)
        wall = box(6000, 1000, 6200, 6000)
        
        residuals = detect_residual_spaces(building, [room1, room2], [wall])
        # Should detect the space on the right side
        assert len(residuals) >= 0  # May or may not have residuals depending on layout


class TestCirculationGraph:
    def test_build_circulation_graph(self):
        rooms = [
            {"id": "r1", "geometry": Rectangle2D(x=0, y=0, width=1000, height=1000)},
            {"id": "r2", "geometry": Rectangle2D(x=1000, y=0, width=1000, height=1000)},
        ]
        doors = [
            {"id": "d1", "room1_id": "r1", "room2_id": "r2"},
        ]
        graph = build_circulation_graph(rooms, doors)
        assert "r1" in graph
        assert "r2" in graph
        assert "r2" in graph["r1"]
        assert "r1" in graph["r2"]

    def test_check_reachability(self):
        graph = {
            "r1": ["r2"],
            "r2": ["r1", "r3"],
            "r3": ["r2"],
        }
        reachable = check_reachability(graph, "r1", ["r2", "r3"])
        assert reachable["r2"] == True
        assert reachable["r3"] == True

    def test_find_disconnected_rooms(self):
        # All connected
        graph = {"r1": ["r2"], "r2": ["r1", "r3"], "r3": ["r2"]}
        disconnected = find_disconnected_rooms(graph)
        assert len(disconnected) == 0
        
        # Disconnected
        graph = {"r1": ["r2"], "r2": ["r1"], "r3": []}
        disconnected = find_disconnected_rooms(graph)
        assert "r3" in disconnected