"""Edit commands for manual editing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from enum import Enum
from uuid import uuid4

from ..core.entities import CAS, Rectangle2D, Point2D, EntityType
from ..config.constants import EditMode, PRECISION_UNIT_MM


class CommandStatus(str, Enum):
    """Command execution status."""
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVERTED = "reverted"


@dataclass
class EditCommand(ABC):
    """Base class for edit commands."""
    command_id: str = field(default_factory=lambda: str(uuid4()))
    command_type: str = ""
    target_id: str = ""
    revision_id: str = ""
    status: CommandStatus = CommandStatus.PENDING
    parameters: dict[str, Any] = field(default_factory=dict)
    previous_state: dict[str, Any] = field(default_factory=dict)
    
    @abstractmethod
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        """Execute command on CAS. Returns (success, errors)."""
        pass
    
    @abstractmethod
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        """Revert command on CAS. Returns (success, errors)."""
        pass
    
    def can_execute(self, cas: CAS, mode: EditMode) -> tuple[bool, str]:
        """Check if command can be executed in given mode."""
        return True, ""


@dataclass
class MoveRoomCommand(EditCommand):
    """Move room to new position."""
    command_type: str = "move_room"
    new_x: int = 0
    new_y: int = 0
    new_orientation: int | None = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        room = next((r for r in cas.rooms if r.id == self.target_id), None)
        if not room:
            return False, [f"Room {self.target_id} not found"]
        
        # Store previous state
        self.previous_state = {
            "x": room.geometry.x,
            "y": room.geometry.y,
            "orientation": room.geometry.orientation,
        }
        
        # Apply move
        room.geometry.x = self.new_x
        room.geometry.y = self.new_y
        if self.new_orientation is not None:
            room.geometry.orientation = self.new_orientation
        
        room.updated_at = cas.generated_at  # Would use current time
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        room = next((r for r in cas.rooms if r.id == self.target_id), None)
        if not room:
            return False, [f"Room {self.target_id} not found"]
        
        room.geometry.x = self.previous_state.get("x", room.geometry.x)
        room.geometry.y = self.previous_state.get("y", room.geometry.y)
        room.geometry.orientation = self.previous_state.get("orientation", room.geometry.orientation)
        return True, []


@dataclass
class ResizeRoomCommand(EditCommand):
    """Resize room dimensions."""
    command_type: str = "resize_room"
    new_width: int | None = None
    new_height: int | None = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        room = next((r for r in cas.rooms if r.id == self.target_id), None)
        if not room:
            return False, [f"Room {self.target_id} not found"]
        
        self.previous_state = {
            "width": room.geometry.width,
            "height": room.geometry.height,
        }
        
        if self.new_width is not None:
            room.geometry.width = self.new_width
        if self.new_height is not None:
            room.geometry.height = self.new_height
        
        room.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        room = next((r for r in cas.rooms if r.id == self.target_id), None)
        if not room:
            return False, [f"Room {self.target_id} not found"]
        
        room.geometry.width = self.previous_state.get("width", room.geometry.width)
        room.geometry.height = self.previous_state.get("height", room.geometry.height)
        return True, []


@dataclass
class MoveWallCommand(EditCommand):
    """Move wall to new position."""
    command_type: str = "move_wall"
    new_start: Point2D | None = None
    new_end: Point2D | None = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        self.previous_state = {
            "start_x": wall.start.x,
            "start_y": wall.start.y,
            "end_x": wall.end.x,
            "end_y": wall.end.y,
        }
        
        if self.new_start:
            wall.start = self.new_start
        if self.new_end:
            wall.end = self.new_end
        
        wall.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        wall.start = Point2D(
            x=self.previous_state.get("start_x", wall.start.x),
            y=self.previous_state.get("start_y", wall.start.y),
        )
        wall.end = Point2D(
            x=self.previous_state.get("end_x", wall.end.x),
            y=self.previous_state.get("end_y", wall.end.y),
        )
        return True, []


@dataclass
class ResizeWallCommand(EditCommand):
    """Resize wall (change length)."""
    command_type: str = "resize_wall"
    new_end: Point2D | None = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        self.previous_state = {
            "end_x": wall.end.x,
            "end_y": wall.end.y,
        }
        
        if self.new_end:
            wall.end = self.new_end
        
        wall.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        wall.end = Point2D(
            x=self.previous_state.get("end_x", wall.end.x),
            y=self.previous_state.get("end_y", wall.end.y),
        )
        return True, []


@dataclass
class ChangeWallThicknessCommand(EditCommand):
    """Change wall thickness."""
    command_type: str = "change_wall_thickness"
    new_thickness_mm: int = 200
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        self.previous_state = {"thickness_mm": wall.thickness_mm}
        wall.thickness_mm = self.new_thickness_mm
        wall.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        wall = next((w for w in cas.walls if w.id == self.target_id), None)
        if not wall:
            return False, [f"Wall {self.target_id} not found"]
        
        wall.thickness_mm = self.previous_state.get("thickness_mm", wall.thickness_mm)
        return True, []


@dataclass
class MoveOpeningCommand(EditCommand):
    """Move door/window opening along wall."""
    command_type: str = "move_opening"
    new_position: float = 0.5  # 0.0 to 1.0
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        opening = next((o for o in cas.openings if o.id == self.target_id), None)
        if not opening:
            return False, [f"Opening {self.target_id} not found"]
        
        if not 0.0 <= self.new_position <= 1.0:
            return False, [f"Invalid position: {self.new_position} (must be 0.0-1.0)"]
        
        self.previous_state = {"position_along_wall": opening.position_along_wall}
        opening.position_along_wall = self.new_position
        opening.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        opening = next((o for o in cas.openings if o.id == self.target_id), None)
        if not opening:
            return False, [f"Opening {self.target_id} not found"]
        
        opening.position_along_wall = self.previous_state.get("position_along_wall", opening.position_along_wall)
        return True, []


@dataclass
class ResizeOpeningCommand(EditCommand):
    """Resize door/window opening."""
    command_type: str = "resize_opening"
    new_width_mm: int | None = None
    new_height_mm: int | None = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        opening = next((o for o in cas.openings if o.id == self.target_id), None)
        if not opening:
            return False, [f"Opening {self.target_id} not found"]
        
        self.previous_state = {
            "width_mm": opening.width_mm,
            "height_mm": opening.height_mm,
        }
        
        if self.new_width_mm is not None:
            opening.width_mm = self.new_width_mm
        if self.new_height_mm is not None:
            opening.height_mm = self.new_height_mm
        
        opening.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        opening = next((o for o in cas.openings if o.id == self.target_id), None)
        if not opening:
            return False, [f"Opening {self.target_id} not found"]
        
        opening.width_mm = self.previous_state.get("width_mm", opening.width_mm)
        opening.height_mm = self.previous_state.get("height_mm", opening.height_mm)
        return True, []


@dataclass
class ModifySpaceRelationshipCommand(EditCommand):
    """Modify spatial relationship between entities."""
    command_type: str = "modify_space_relationship"
    relationship_type: str = "adjacency"
    target_id: str = ""  # Second entity
    new_parameters: dict[str, Any] = field(default_factory=dict)
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        rel = next((r for r in cas.relationships 
                   if r.source_id == self.target_id and r.target_id == self.parameters.get("target_id")), None)
        if not rel:
            return False, [f"Relationship not found"]
        
        self.previous_state = {
            "relationship_type": rel.relationship_type,
            "parameters": rel.parameters.copy(),
        }
        
        rel.relationship_type = self.relationship_type
        rel.parameters = self.new_parameters
        rel.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        rel = next((r for r in cas.relationships 
                   if r.source_id == self.target_id and r.target_id == self.parameters.get("target_id")), None)
        if not rel:
            return False, [f"Relationship not found"]
        
        rel.relationship_type = self.previous_state.get("relationship_type", rel.relationship_type)
        rel.parameters = self.previous_state.get("parameters", rel.parameters)
        return True, []


@dataclass
class ModifyMaterialCommand(EditCommand):
    """Modify material/finish of entity."""
    command_type: str = "modify_material"
    material_type: str = "wall"  # wall, floor, ceiling, frame
    new_material: str = ""
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        # Find entity (room, wall, opening)
        for room in cas.rooms:
            if room.id == self.target_id:
                self.previous_state = {"finishes": room.finishes.copy()}
                room.finishes[self.material_type] = self.new_material
                room.updated_at = cas.generated_at
                self.status = CommandStatus.COMPLETED
                return True, []
        
        for wall in cas.walls:
            if wall.id == self.target_id:
                if self.material_type == "wall":
                    self.previous_state = {"material": wall.material}
                    wall.material = self.new_material
                elif self.material_type == "finish_left":
                    self.previous_state = {"finish_left": wall.finish_left}
                    wall.finish_left = self.new_material
                elif self.material_type == "finish_right":
                    self.previous_state = {"finish_right": wall.finish_right}
                    wall.finish_right = self.new_material
                wall.updated_at = cas.generated_at
                self.status = CommandStatus.COMPLETED
                return True, []
        
        for opening in cas.openings:
            if opening.id == self.target_id:
                if self.material_type == "frame":
                    self.previous_state = {"frame_material": opening.frame_material}
                    opening.frame_material = self.new_material
                opening.updated_at = cas.generated_at
                self.status = CommandStatus.COMPLETED
                return True, []
        
        return False, [f"Entity {self.target_id} not found or material type invalid"]
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        # Similar to execute but restore previous_state
        return True, []


@dataclass
class ModifyBuildingParametersCommand(EditCommand):
    """Modify building-level parameters."""
    command_type: str = "modify_building_parameters"
    parameter_name: str = ""
    new_value: Any = None
    
    def execute(self, cas: CAS) -> tuple[bool, list[str]]:
        if not cas.buildings:
            return False, ["No building in CAS"]
        
        building = cas.buildings[0]
        if not hasattr(building, self.parameter_name):
            return False, [f"Building has no parameter {self.parameter_name}"]
        
        self.previous_state = {self.parameter_name: getattr(building, self.parameter_name)}
        setattr(building, self.parameter_name, self.new_value)
        building.updated_at = cas.generated_at
        self.status = CommandStatus.COMPLETED
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        if not cas.buildings:
            return False, ["No building in CAS"]
        
        building = cas.buildings[0]
        for param, value in self.previous_state.items():
            setattr(building, param, value)
        return True, []


# =============================================================================
# Command Factory
# =============================================================================

def create_command(command_type: str, **kwargs) -> EditCommand:
    """Factory to create edit commands."""
    commands = {
        "move_room": MoveRoomCommand,
        "resize_room": ResizeRoomCommand,
        "move_wall": MoveWallCommand,
        "resize_wall": ResizeWallCommand,
        "change_wall_thickness": ChangeWallThicknessCommand,
        "move_opening": MoveOpeningCommand,
        "resize_opening": ResizeOpeningCommand,
        "modify_space_relationship": ModifySpaceRelationshipCommand,
        "modify_material": ModifyMaterialCommand,
        "modify_building_parameters": ModifyBuildingParametersCommand,
    }
    
    if command_type not in commands:
        raise ValueError(f"Unknown command type: {command_type}")
    
    return commands[command_type](**kwargs)