"""Parametric CAD models for FreeCAD."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from enum import Enum
from uuid import uuid4

from ..core.entities import Rectangle2D, Point2D


class FCObjectType(str, Enum):
    """FreeCAD object types."""
    DOCUMENT = "document"
    BUILDING = "building"
    FLOOR = "floor"
    SLAB = "slab"
    WALL = "wall"
    DOOR = "door"
    WINDOW = "window"
    ROOF = "roof"
    STAIR = "stair"
    ROOM = "room"
    SPACE = "space"


@dataclass
class FCObject:
    """Base FreeCAD object."""
    fc_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    object_type: FCObjectType = FCObjectType.BUILDING
    parent_id: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)
    placement: dict[str, Any] = field(default_factory=dict)
    visibility: bool = True


@dataclass
class FCBuilding(FCObject):
    """FreeCAD building object."""
    object_type: FCObjectType = FCObjectType.BUILDING
    footprint: Rectangle2D | None = None
    floors: list[str] = field(default_factory=list)  # FC floor IDs


@dataclass
class FCFloor(FCObject):
    """FreeCAD floor object."""
    object_type: FCObjectType = FCObjectType.FLOOR
    level: int = 0
    height: int = 3000
    rooms: list[str] = field(default_factory=list)
    walls: list[str] = field(default_factory=list)
    slabs: list[str] = field(default_factory=list)


@dataclass
class FCSlab(FCObject):
    """FreeCAD slab object."""
    object_type: FCObjectType = FCObjectType.SLAB
    floor_id: str = ""
    outline: Rectangle2D | None = None
    thickness: int = 200
    material: str = "concrete"


@dataclass
class FCWall(FCObject):
    """FreeCAD wall object."""
    object_type: FCObjectType = FCObjectType.WALL
    floor_id: str = ""
    start: Point2D | None = None
    end: Point2D | None = None
    thickness: int = 200
    height: int = 3000
    material: str = "concrete"
    openings: list[str] = field(default_factory=list)  # Door/window IDs


@dataclass
class FCDoor(FCObject):
    """FreeCAD door object."""
    object_type: FCObjectType = FCObjectType.DOOR
    wall_id: str = ""
    position: float = 0.5  # 0.0 to 1.0 along wall
    width: int = 900
    height: int = 2100
    swing_direction: str = "left"
    frame_width: int = 50
    material: str = "wood"


@dataclass
class FCWindow(FCObject):
    """FreeCAD window object."""
    object_type: FCObjectType = FCObjectType.WINDOW
    wall_id: str = ""
    position: float = 0.5
    width: int = 1200
    height: int = 1500
    sill_height: int = 900
    frame_width: int = 50
    material: str = "aluminum"


@dataclass
class FCRoof(FCObject):
    """FreeCAD roof object."""
    object_type: FCObjectType = FCObjectType.ROOF
    building_id: str = ""
    roof_type: str = "flat"  # flat, gable, hip, shed
    pitch: float = 0.0
    overhang: int = 500
    material: str = "tiles"


@dataclass
class FCStair(FCObject):
    """FreeCAD stair object."""
    object_type: FCObjectType = FCObjectType.STAIR
    floor_id: str = ""
    start: Point2D | None = None
    end: Point2D | None = None
    width: int = 1000
    rise: int = 180
    run: int = 280
    flights: int = 1
    landing_size: int = 1000


# =============================================================================
# CAS to FCObject Mapping
# =============================================================================

def create_fc_objects_from_cas(cas: Any) -> dict[str, FCObject]:
    """Create FreeCAD objects from CAS.
    
    Returns dict of fc_id -> FCObject.
    """
    from ..core.entities import CAS
    
    if not isinstance(cas, CAS):
        raise TypeError("Expected CAS object")
    
    objects = {}
    
    if not cas.buildings:
        return objects
    
    building = cas.buildings[0]
    
    # Create building
    fc_building = FCBuilding(
        name=building.name,
        footprint=building.footprint,
    )
    objects[fc_building.fc_id] = fc_building
    
    # Create floors
    for floor in cas.floors:
        if floor.building_id != building.id:
            continue
        
        fc_floor = FCFloor(
            name=floor.name or f"Floor {floor.level}",
            level=floor.level,
            height=floor.height_mm,
            parent_id=fc_building.fc_id,
        )
        objects[fc_floor.fc_id] = fc_floor
        fc_building.floors.append(fc_floor.fc_id)
        
        # Create slab for floor
        fc_slab = FCSlab(
            name=f"Slab {floor.level}",
            floor_id=fc_floor.fc_id,
            outline=floor.footprint,
            thickness=200,
            parent_id=fc_floor.fc_id,
        )
        objects[fc_slab.fc_id] = fc_slab
        fc_floor.slabs.append(fc_slab.fc_id)
        
        # Create rooms
        for room in cas.rooms:
            if room.floor_id != floor.id:
                continue
            
            fc_room = FCObject(
                name=room.name,
                object_type=FCObjectType.ROOM,
                parent_id=fc_floor.fc_id,
                properties={
                    "room_type": room.room_type,
                    "finishes": room.finishes,
                },
                placement={
                    "x": room.geometry.x,
                    "y": room.geometry.y,
                    "width": room.geometry.width,
                    "height": room.geometry.height,
                    "orientation": room.geometry.orientation,
                },
            )
            objects[fc_room.fc_id] = fc_room
            fc_floor.rooms.append(fc_room.fc_id)
        
        # Create walls
        for wall in cas.walls:
            if wall.floor_id != floor.id:
                continue
            
            fc_wall = FCWall(
                name=f"Wall {wall.id[:8]}",
                floor_id=fc_floor.fc_id,
                start=wall.start,
                end=wall.end,
                thickness=wall.thickness_mm,
                height=wall.height_mm,
                material=wall.material,
                parent_id=fc_floor.fc_id,
            )
            objects[fc_wall.fc_id] = fc_wall
            fc_floor.walls.append(fc_wall.fc_id)
        
        # Create openings (doors/windows)
        for opening in cas.openings:
            wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
            if not wall or wall.floor_id != floor.id:
                continue
            
            fc_wall = objects.get(next((oid for oid, o in objects.items() 
                                      if isinstance(o, FCWall) and 
                                      o.start == wall.start and o.end == wall.end), None))
            
            if opening.opening_type.value == "door":
                fc_opening = FCDoor(
                    name=f"Door {opening.id[:8]}",
                    wall_id=fc_wall.fc_id if fc_wall else "",
                    position=opening.position_along_wall,
                    width=opening.width_mm,
                    height=opening.height_mm,
                    swing_direction=opening.swing_direction,
                    frame_width=opening.frame_width_mm,
                    material=opening.frame_material,
                    parent_id=fc_wall.fc_id if fc_wall else fc_floor.fc_id,
                )
            else:
                fc_opening = FCWindow(
                    name=f"Window {opening.id[:8]}",
                    wall_id=fc_wall.fc_id if fc_wall else "",
                    position=opening.position_along_wall,
                    width=opening.width_mm,
                    height=opening.height_mm,
                    sill_height=opening.sill_height_mm,
                    frame_width=opening.frame_width_mm,
                    material=opening.frame_material,
                    parent_id=fc_wall.fc_id if fc_wall else fc_floor.fc_id,
                )
            
            objects[fc_opening.fc_id] = fc_opening
            if fc_wall:
                fc_wall.openings.append(fc_opening.fc_id)
    
    return objects


def cas_to_fc_mapping(cas: Any) -> dict[str, str]:
    """Create mapping from CAS entity IDs to FC object IDs."""
    # This would be populated during FC object creation
    return {}