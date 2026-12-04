"""Floor plan drawing generation."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass
import math

from ..core.entities import CAS, CGS, Rectangle2D, Point2D
from ..config.constants import (
    DEFAULT_DRAWING_SCALE,
    LINE_WEIGHT_THIN, LINE_WEIGHT_MEDIUM, LINE_WEIGHT_THICK, LINE_WEIGHT_VERY_THICK,
    PRECISION_UNIT_MM,
)
from .engine import DrawingData, DrawingSpec


@dataclass
class DrawStyle:
    """Drawing style for entities."""
    line_weight: float = 0.25
    line_color: str = "#000000"
    fill_color: str | None = None
    line_type: str = "solid"  # solid, dashed, dotted


class FloorPlanDrawer:
    """Draws floor plans from CAS/CGS."""
    
    def __init__(self):
        self.styles = {
            "wall_external": DrawStyle(line_weight=0.5, line_color="#000000"),
            "wall_internal": DrawStyle(line_weight=0.35, line_color="#333333"),
            "wall_party": DrawStyle(line_weight=0.35, line_color="#666666", line_type="dashed"),
            "door": DrawStyle(line_weight=0.25, line_color="#000000"),
            "window": DrawStyle(line_weight=0.25, line_color="#0066CC"),
            "room_label": DrawStyle(line_weight=0.13, line_color="#000000"),
            "dimension": DrawStyle(line_weight=0.13, line_color="#000000"),
            "grid": DrawStyle(line_weight=0.13, line_color="#CCCCCC", line_type="dotted"),
            "hatch": DrawStyle(line_weight=0.13, line_color="#999999"),
        }
    
    def draw_floor_plan(self, cas: CAS, cgs: CGS | None, spec: DrawingSpec) -> DrawingData:
        """Draw basic floor plan."""
        data = DrawingData()
        data.scale = spec.scale
        data.paper_size = spec.paper_size
        data.orientation = spec.orientation
        data.title_block = spec.title_block
        
        if not cas.buildings:
            return data
        
        building = cas.buildings[0]
        
        # Draw building footprint
        self._draw_rectangle(data, "footprint", building.footprint, self.styles["wall_external"])
        
        # Draw floors
        for floor in cas.floors:
            if floor.building_id != building.id:
                continue
            
            # Draw rooms
            for room in cas.rooms:
                if room.floor_id != floor.id:
                    continue
                self._draw_room(data, room, floor)
            
            # Draw walls
            for wall in cas.walls:
                if wall.floor_id != floor.id:
                    continue
                self._draw_wall(data, wall)
            
            # Draw openings
            for opening in cas.openings:
                wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
                if wall and wall.floor_id == floor.id:
                    self._draw_opening(data, opening, wall)
        
        # Add room labels
        if spec.show_annotations:
            for room in cas.rooms:
                self._add_room_label(data, room)
        
        return data
    
    def draw_dimensioned_plan(self, cas: CAS, cgs: CGS | None, spec: DrawingSpec) -> DrawingData:
        """Draw dimensioned floor plan."""
        data = self.draw_floor_plan(cas, cgs, spec)
        
        if not spec.show_dimensions:
            return data
        
        if not cas.buildings:
            return data
        
        building = cas.buildings[0]
        
        # Add overall dimensions
        self._add_overall_dimensions(data, building.footprint)
        
        # Add room dimensions
        for floor in cas.floors:
            for room in cas.rooms:
                if room.floor_id != floor.id:
                    continue
                self._add_room_dimensions(data, room)
        
        return data
    
    def draw_wall_layout(self, cas: CAS, cgs: CGS | None, spec: DrawingSpec) -> DrawingData:
        """Draw wall layout with thickness."""
        data = DrawingData()
        data.scale = spec.scale
        data.paper_size = spec.paper_size
        data.orientation = spec.orientation
        data.title_block = spec.title_block
        
        if not cas.buildings:
            return data
        
        building = cas.buildings[0]
        
        for floor in cas.floors:
            if floor.building_id != building.id:
                continue
            
            for wall in cas.walls:
                if wall.floor_id != floor.id:
                    continue
                self._draw_wall_with_thickness(data, wall)
            
            for opening in cas.openings:
                wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
                if wall and wall.floor_id == floor.id:
                    self._draw_opening_in_wall(data, opening, wall)
        
        return data
    
    # =========================================================================
    # Drawing Primitives
    # =========================================================================
    
    def _draw_rectangle(self, data: DrawingData, layer: str, rect: Rectangle2D, style: DrawStyle) -> None:
        """Draw rectangle."""
        entities = data.layers.setdefault(layer, [])
        
        entities.append({
            "type": "rectangle",
            "x": rect.x,
            "y": rect.y,
            "width": rect.width,
            "height": rect.height,
            "style": {
                "line_weight": style.line_weight,
                "line_color": style.line_color,
                "fill_color": style.fill_color,
                "line_type": style.line_type,
            }
        })
    
    def _draw_room(self, data: DrawingData, room: Any, floor: Any) -> None:
        """Draw room outline and hatch."""
        layer = f"rooms_{floor.id}"
        entities = data.layers.setdefault(layer, [])
        
        geom = room.geometry
        
        # Room outline (thin)
        entities.append({
            "type": "rectangle",
            "x": geom.x,
            "y": geom.y,
            "width": geom.width,
            "height": geom.height,
            "style": {
                "line_weight": 0.13,
                "line_color": "#666666",
                "fill_color": None,
                "line_type": "solid",
            }
        })
        
        # Room hatch (optional)
        if room.room_type in ["bathroom", "kitchen"]:
            entities.append({
                "type": "hatch",
                "x": geom.x,
                "y": geom.y,
                "width": geom.width,
                "height": geom.height,
                "pattern": "diagonal" if room.room_type == "bathroom" else "cross",
                "style": {
                    "line_weight": 0.13,
                    "line_color": "#999999",
                    "line_type": "solid",
                }
            })
    
    def _draw_wall(self, data: DrawingData, wall: Any) -> None:
        """Draw wall centerline."""
        layer = "walls"
        entities = data.layers.setdefault(layer, [])
        
        style = self.styles["wall_external"] if wall.wall_type == "external" else self.styles["wall_internal"]
        
        entities.append({
            "type": "line",
            "x1": wall.start.x,
            "y1": wall.start.y,
            "x2": wall.end.x,
            "y2": wall.end.y,
            "style": {
                "line_weight": style.line_weight,
                "line_color": style.line_color,
                "line_type": style.line_type,
            }
        })
    
    def _draw_wall_with_thickness(self, data: DrawingData, wall: Any) -> None:
        """Draw wall with thickness (two parallel lines)."""
        layer = "walls_thick"
        entities = data.layers.setdefault(layer, [])
        
        dx = wall.end.x - wall.start.x
        dy = wall.end.y - wall.start.y
        length = math.hypot(dx, dy)
        
        if length == 0:
            return
        
        ux, uy = dx / length, dy / length
        px_perp, py_perp = -uy, ux
        half_thick = (wall.thickness_mm / 2.0)
        
        style = self.styles["wall_external"] if wall.wall_type == "external" else self.styles["wall_internal"]
        
        # Two parallel lines for wall thickness
        entities.append({
            "type": "line",
            "x1": (wall.start.x + px_perp * half_thick),
            "y1": (wall.start.y + py_perp * half_thick),
            "x2": (wall.end.x + px_perp * half_thick),
            "y2": (wall.end.y + py_perp * half_thick),
            "style": {
                "line_weight": style.line_weight,
                "line_color": style.line_color,
                "line_type": style.line_type,
            }
        })
        
        entities.append({
            "type": "line",
            "x1": (wall.start.x - px_perp * half_thick),
            "y1": (wall.start.y - py_perp * half_thick),
            "x2": (wall.end.x - px_perp * half_thick),
            "y2": (wall.end.y - py_perp * half_thick),
            "style": {
                "line_weight": style.line_weight,
                "line_color": style.line_color,
                "line_type": style.line_type,
            }
        })
    
    def _draw_opening(self, data: DrawingData, opening: Any, wall: Any) -> None:
        """Draw door/window opening."""
        layer = "openings"
        entities = data.layers.setdefault(layer, [])
        
        dx = wall.end.x - wall.start.x
        dy = wall.end.y - wall.start.y
        length = math.hypot(dx, dy)
        
        if length == 0:
            return
        
        ux, uy = dx / length, dy / length
        px = wall.start.x + ux * length * opening.position_along_wall
        py = wall.start.y + uy * length * opening.position_along_wall
        
        # Perpendicular for swing
        px_perp, py_perp = -uy, ux
        
        style = self.styles["door"] if opening.opening_type.value == "door" else self.styles["window"]
        
        if opening.opening_type.value == "door":
            # Draw door swing arc
            swing_len = opening.width_mm
            entities.append({
                "type": "arc",
                "cx": px,
                "cy": py,
                "radius": swing_len,
                "start_angle": 0,
                "end_angle": 90 if opening.swing_direction == "left" else -90,
                "style": {
                    "line_weight": style.line_weight,
                    "line_color": style.line_color,
                    "line_type": style.line_type,
                }
            })
            # Door leaf
            entities.append({
                "type": "line",
                "x1": (px - px_perp * opening.width_mm / 2),
                "y1": (py - py_perp * opening.width_mm / 2),
                "x2": (px + px_perp * opening.width_mm / 2),
                "y2": (py + py_perp * opening.width_mm / 2),
                "style": {
                    "line_weight": style.line_weight,
                    "line_color": style.line_color,
                    "line_type": style.line_type,
                }
            })
        else:
            # Window - just opening line
            entities.append({
                "type": "line",
                "x1": (px - px_perp * opening.width_mm / 2),
                "y1": (py - py_perp * opening.width_mm / 2),
                "x2": (px + px_perp * opening.width_mm / 2),
                "y2": (py + py_perp * opening.width_mm / 2),
                "style": {
                    "line_weight": style.line_weight,
                    "line_color": style.line_color,
                    "line_type": style.line_type,
                }
            })
    
    def _draw_opening_in_wall(self, data: DrawingData, opening: Any, wall: Any) -> None:
        """Draw opening in wall layout."""
        self._draw_opening(data, opening, wall)
    
    def _add_room_label(self, data: DrawingData, room: Any) -> None:
        """Add room label."""
        geom = room.geometry
        data.annotations.append({
            "type": "text",
            "x": (geom.x + geom.width / 2),
            "y": (geom.y + geom.height / 2),
            "text": f"{room.name}\n{room.room_type}",
            "style": {
                "line_weight": self.styles["room_label"].line_weight,
                "line_color": self.styles["room_label"].line_color,
            },
            "alignment": "center",
        })
        
        # Area label
        area_m2 = (geom.width * geom.height * 0.25) / 1_000_000
        data.annotations.append({
            "type": "text",
            "x": (geom.x + geom.width / 2),
            "y": (geom.y + geom.height / 2 + 20),
            "text": f"{area_m2:.2f} m²",
            "style": {
                "line_weight": 0.13,
                "line_color": "#666666",
            },
            "alignment": "center",
        })
    
    def _add_overall_dimensions(self, data: DrawingData, footprint: Rectangle2D) -> None:
        """Add overall building dimensions."""
        # Horizontal dimension
        data.dimensions.append({
            "type": "linear",
            "x1": footprint.x,
            "y1": (footprint.y - 30),
            "x2": (footprint.x + footprint.width),
            "y2": (footprint.y - 30),
            "text": f"{footprint.width * 0.5 / 1000:.2f} m",
            "style": {
                "line_weight": self.styles["dimension"].line_weight,
                "line_color": self.styles["dimension"].line_color,
            }
        })
        
        # Vertical dimension
        data.dimensions.append({
            "type": "linear",
            "x1": (footprint.x - 30),
            "y1": footprint.y,
            "x2": (footprint.x - 30),
            "y2": (footprint.y + footprint.height),
            "text": f"{footprint.height * 0.5 / 1000:.2f} m",
            "style": {
                "line_weight": self.styles["dimension"].line_weight,
                "line_color": self.styles["dimension"].line_color,
            }
        })
    
    def _add_room_dimensions(self, data: DrawingData, room: Any) -> None:
        """Add room dimensions."""
        geom = room.geometry
        
        # Width dimension
        data.dimensions.append({
            "type": "linear",
            "x1": geom.x,
            "y1": (geom.y - 15),
            "x2": (geom.x + geom.width),
            "y2": (geom.y - 15),
            "text": f"{geom.width * 0.5 / 1000:.2f} m",
            "style": {
                "line_weight": self.styles["dimension"].line_weight,
                "line_color": self.styles["dimension"].line_color,
            }
        })
        
        # Height dimension
        data.dimensions.append({
            "type": "linear",
            "x1": (geom.x - 15),
            "y1": geom.y,
            "x2": (geom.x - 15),
            "y2": (geom.y + geom.height),
            "text": f"{geom.height * 0.5 / 1000:.2f} m",
            "style": {
                "line_weight": self.styles["dimension"].line_weight,
                "line_color": self.styles["dimension"].line_color,
            }
        })