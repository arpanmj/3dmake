"""Drawing annotations, symbols, and labels."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from enum import Enum

from ..core.entities import Point2D, Rectangle2D
from ..config.constants import PRECISION_UNIT_MM


class AnnotationType(str, Enum):
    """Types of annotations."""
    ROOM_LABEL = "room_label"
    AREA_LABEL = "area_label"
    DIMENSION = "dimension"
    DOOR_SYMBOL = "door_symbol"
    WINDOW_SYMBOL = "window_symbol"
    WALL_TAG = "wall_tag"
    GRID_LINE = "grid_line"
    GRID_BUBBLE = "grid_bubble"
    NORTH_ARROW = "north_arrow"
    SCALE_BAR = "scale_bar"
    REVISION_CLOUD = "revision_cloud"
    KEYNOTE = "keynote"


@dataclass
class Annotation:
    """Base annotation."""
    annotation_id: str
    annotation_type: AnnotationType
    position: Point2D = field(default_factory=lambda: Point2D(x=0, y=0))
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class RoomLabel(Annotation):
    """Room name and area label."""
    annotation_type: AnnotationType = AnnotationType.ROOM_LABEL
    room_name: str = ""
    room_type: str = ""
    area_m2: float = 0.0
    font_size: float = 2.5
    show_area: bool = True


@dataclass
class DimensionLine(Annotation):
    """Linear dimension."""
    annotation_type: AnnotationType = AnnotationType.DIMENSION
    start: Point2D = None
    end: Point2D = None
    offset: float = 15.0  # mm from object
    text: str = ""
    precision: int = 2  # decimal places


@dataclass
class DoorSymbol(Annotation):
    """Door swing symbol."""
    annotation_type: AnnotationType = AnnotationType.DOOR_SYMBOL
    wall_start: Point2D = None
    wall_end: Point2D = None
    position: float = 0.5  # along wall
    width: float = 900  # mm
    swing: str = "left"  # left, right, sliding
    swing_angle: float = 90.0


@dataclass
class WindowSymbol(Annotation):
    """Window symbol."""
    annotation_type: AnnotationType = AnnotationType.WINDOW_SYMBOL
    wall_start: Point2D = None
    wall_end: Point2D = None
    position: float = 0.5
    width: float = 1200
    height: float = 1500
    sill_height: float = 900


@dataclass
class NorthArrow(Annotation):
    """North arrow symbol."""
    annotation_type: AnnotationType = AnnotationType.NORTH_ARROW
    size: float = 10.0  # mm


@dataclass
class ScaleBar(Annotation):
    """Graphic scale bar."""
    annotation_type: AnnotationType = AnnotationType.SCALE_BAR
    scale: int = 100  # 1:100
    length_m: float = 5.0  # meters
    segments: int = 5


@dataclass
class RevisionCloud(Annotation):
    """Revision cloud."""
    annotation_type: AnnotationType = AnnotationType.REVISION_CLOUD
    bounds: Rectangle2D = None
    revision_id: str = ""
    revision_number: int = 1


def create_room_label(room_id: str, room_name: str, room_type: str, 
                      area_m2: float, position: Point2D) -> RoomLabel:
    """Create room label annotation."""
    return RoomLabel(
        annotation_id=f"label_{room_id}",
        position=position,
        room_name=room_name,
        room_type=room_type,
        area_m2=area_m2,
    )


def create_dimension(start: Point2D, end: Point2D, offset: float = 15.0) -> DimensionLine:
    """Create dimension line annotation."""
    return DimensionLine(
        annotation_id=f"dim_{start.x}_{start.y}_{end.x}_{end.y}",
        start=start,
        end=end,
        offset=offset,
    )


def create_door_symbol(wall_start: Point2D, wall_end: Point2D, 
                       position: float, width: float, swing: str = "left") -> DoorSymbol:
    """Create door symbol annotation."""
    return DoorSymbol(
        annotation_id=f"door_{wall_start.x}_{wall_start.y}",
        wall_start=wall_start,
        wall_end=wall_end,
        position=position,
        width=width,
        swing=swing,
    )


def create_window_symbol(wall_start: Point2D, wall_end: Point2D,
                         position: float, width: float, height: float,
                         sill_height: float) -> WindowSymbol:
    """Create window symbol annotation."""
    return WindowSymbol(
        annotation_id=f"window_{wall_start.x}_{wall_start.y}",
        wall_start=wall_start,
        wall_end=wall_end,
        position=position,
        width=width,
        height=height,
        sill_height=sill_height,
    )


def create_north_arrow(position: Point2D, size: float = 10.0) -> NorthArrow:
    """Create north arrow annotation."""
    return NorthArrow(
        annotation_id=f"north_{position.x}_{position.y}",
        position=position,
        size=size,
    )


def create_scale_bar(scale: int, position: Point2D, 
                     length_m: float = 5.0, segments: int = 5) -> ScaleBar:
    """Create scale bar annotation."""
    return ScaleBar(
        annotation_id=f"scale_{scale}",
        position=position,
        scale=scale,
        length_m=length_m,
        segments=segments,
    )


def create_revision_cloud(bounds: Rectangle2D, revision_id: str, 
                          revision_number: int = 1) -> RevisionCloud:
    """Create revision cloud annotation."""
    return RevisionCloud(
        annotation_id=f"revcloud_{revision_id}",
        bounds=bounds,
        revision_id=revision_id,
        revision_number=revision_number,
    )


# =========================================================================
# Symbol Generation for Export
# =========================================================================

def generate_door_symbol_paths(annotation: DoorSymbol, unit_mm: float) -> list[dict]:
    """Generate drawing paths for door symbol."""
    import math
    
    ws, we = annotation.wall_start, annotation.wall_end
    dx = we.x - ws.x
    dy = we.y - ws.y
    length = math.hypot(dx, dy)
    
    if length == 0:
        return []
    
    ux, uy = dx / length, dy / length
    px = ws.x + ux * length * annotation.position
    py = ws.y + uy * length * annotation.position
    
    # Perpendicular
    px_perp, py_perp = -uy, ux
    half_w = annotation.width / 2.0
    
    paths = []
    
    # Door leaf (arc)
    swing_r = annotation.width * unit_mm
    paths.append({
        "type": "arc",
        "cx": px * unit_mm,
        "cy": py * unit_mm,
        "radius": swing_r,
        "start_angle": 0,
        "end_angle": annotation.swing_angle if annotation.swing == "left" else -annotation.swing_angle,
    })
    
    # Door leaf line (closed position)
    paths.append({
        "type": "line",
        "x1": (px - px_perp * half_w) * unit_mm,
        "y1": (py - py_perp * half_w) * unit_mm,
        "x2": (px + px_perp * half_w) * unit_mm,
        "y2": (py + py_perp * half_w) * unit_mm,
    })
    
    return paths


def generate_window_symbol_paths(annotation: WindowSymbol, unit_mm: float) -> list[dict]:
    """Generate drawing paths for window symbol."""
    import math
    
    ws, we = annotation.wall_start, annotation.wall_end
    dx = we.x - ws.x
    dy = we.y - ws.y
    length = math.hypot(dx, dy)
    
    if length == 0:
        return []
    
    ux, uy = dx / length, dy / length
    px = ws.x + ux * length * annotation.position
    py = ws.y + uy * length * annotation.position
    
    px_perp, py_perp = -uy, ux
    half_w = annotation.width / 2.0
    
    paths = []
    
    # Window opening (double line)
    paths.append({
        "type": "line",
        "x1": (px - px_perp * half_w) * unit_mm,
        "y1": (py - py_perp * half_w) * unit_mm,
        "x2": (px + px_perp * half_w) * unit_mm,
        "y2": (py + py_perp * half_w) * unit_mm,
    })
    
    # Sill line (offset inward)
    sill_offset = annotation.sill_height * unit_mm
    paths.append({
        "type": "line",
        "x1": (px - px_perp * half_w) * unit_mm,
        "y1": (py - py_perp * half_w) * unit_mm + sill_offset,
        "x2": (px + px_perp * half_w) * unit_mm,
        "y2": (py + py_perp * half_w) * unit_mm + sill_offset,
    })
    
    return paths


def generate_north_arrow_paths(annotation: NorthArrow, unit_mm: float) -> list[dict]:
    """Generate drawing paths for north arrow."""
    size = annotation.size * unit_mm
    cx, cy = annotation.position.x * unit_mm, annotation.position.y * unit_mm
    
    paths = [
        {
            "type": "polygon",
            "points": [
                (cx, cy + size),
                (cx - size * 0.3, cy - size * 0.3),
                (cx + size * 0.3, cy - size * 0.3),
            ],
            "style": "fill",
        },
        {
            "type": "text",
            "x": cx,
            "y": cy - size * 0.5,
            "text": "N",
            "alignment": "center",
        },
    ]
    
    return paths


def generate_scale_bar_paths(annotation: ScaleBar, unit_mm: float) -> list[dict]:
    """Generate drawing paths for scale bar."""
    scale = annotation.scale
    length_m = annotation.length_m
    segments = annotation.segments
    
    # Real length in mm
    real_length_mm = length_m * 1000
    # Drawing length at scale
    drawing_length_mm = real_length_mm / scale
    segment_length = drawing_length_mm / segments
    
    cx, cy = annotation.position.x * unit_mm, annotation.position.y * unit_mm
    
    paths = []
    
    for i in range(segments):
        x1 = cx + i * segment_length
        x2 = cx + (i + 1) * segment_length
        y = cy
        
        # Segment line
        paths.append({
            "type": "line",
            "x1": x1, "y1": y,
            "x2": x2, "y2": y,
        })
        
        # Tick marks
        if i % 2 == 0:
            paths.append({
                "type": "line",
                "x1": x1, "y1": y - 2,
                "x2": x1, "y2": y + 2,
            })
            paths.append({
                "type": "line",
                "x1": x2, "y1": y - 2,
                "x2": x2, "y2": y + 2,
            })
    
    # Labels
    for i in range(0, segments + 1, 2):
        x = cx + i * segment_length
        label = f"{i * length_m / segments:.0f}m"
        paths.append({
            "type": "text",
            "x": x,
            "y": cy + 5,
            "text": label,
            "alignment": "center",
        })
    
    return paths


# Need to add missing import
from dataclasses import field