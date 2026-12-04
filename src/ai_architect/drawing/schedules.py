"""Schedule generation for drawings."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field

from ..core.entities import CAS


@dataclass
class ScheduleData:
    """Schedule data for export."""
    title: str = ""
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    column_widths: list[float] = field(default_factory=list)
    total_row: list[str] | None = None


class ScheduleGenerator:
    """Generates schedules from CAS."""
    
    def generate_area_schedule(self, cas: CAS) -> ScheduleData:
        """Generate room area schedule."""
        headers = ["Room", "Type", "Level", "Width (m)", "Height (m)", "Area (m²)", "Finishes"]
        rows = []
        total_area = 0.0
        
        for room in cas.rooms:
            w = room.geometry.width * 0.5 / 1000
            h = room.geometry.height * 0.5 / 1000
            area = w * h
            total_area += area
            
            finishes = ", ".join(f"{k}: {v}" for k, v in room.finishes.items())
            
            rows.append([
                room.name,
                room.room_type,
                str(next((f.level for f in cas.floors if f.id == room.floor_id), "")),
                f"{w:.2f}",
                f"{h:.2f}",
                f"{area:.2f}",
                finishes,
            ])
        
        return ScheduleData(
            title="Area Schedule",
            headers=headers,
            rows=rows,
            total_row=["", "", "", "", "Total", f"{total_area:.2f}", ""],
        )
    
    def generate_door_schedule(self, cas: CAS) -> ScheduleData:
        """Generate door schedule."""
        headers = ["Mark", "Room", "Type", "Width (mm)", "Height (mm)", "Fire Rating", "Acoustic", "Hardware"]
        rows = []
        
        for opening in cas.openings:
            if opening.opening_type.value != "door":
                continue
            
            # Find room
            wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
            room_name = ""
            if wall:
                room = next((r for r in cas.rooms 
                           if r.floor_id == wall.floor_id and 
                           self._room_uses_wall(r, wall, cas)), None)
                if room:
                    room_name = room.name
            
            fire = f"{opening.fire_rating_minutes} min" if opening.fire_rating_minutes else "-"
            acoustic = f"{opening.acoustic_rating_db} dB" if opening.acoustic_rating_db else "-"
            
            rows.append([
                opening.id[:8],
                room_name,
                "Door",
                str(opening.width_mm),
                str(opening.height_mm),
                fire,
                acoustic,
                opening.frame_material,
            ])
        
        return ScheduleData(title="Door Schedule", headers=headers, rows=rows)
    
    def generate_window_schedule(self, cas: CAS) -> ScheduleData:
        """Generate window schedule."""
        headers = ["Mark", "Room", "Type", "Width (mm)", "Height (mm)", "Sill (mm)", "Glazing", "Frame"]
        rows = []
        
        for opening in cas.openings:
            if opening.opening_type.value != "window":
                continue
            
            wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
            room_name = ""
            if wall:
                room = next((r for r in cas.rooms 
                           if r.floor_id == wall.floor_id and 
                           self._room_uses_wall(r, wall, cas)), None)
                if room:
                    room_name = room.name
            
            rows.append([
                opening.id[:8],
                room_name,
                "Window",
                str(opening.width_mm),
                str(opening.height_mm),
                str(opening.sill_height_mm),
                "Double glazed",  # Would come from specs
                opening.frame_material,
            ])
        
        return ScheduleData(title="Window Schedule", headers=headers, rows=rows)
    
    def _room_uses_wall(self, room: Any, wall: Any, cas: CAS) -> bool:
        """Check if room uses a wall (simplified)."""
        # Check if room geometry shares edge with wall
        rg = room.geometry
        wx1, wy1 = wall.start.x, wall.start.y
        wx2, wy2 = wall.end.x, wall.end.y
        
        # Wall is horizontal
        if wy1 == wy2:
            wall_y = wy1
            if abs(rg.y - wall_y) < 1 or abs(rg.y + rg.height - wall_y) < 1:
                return True
        # Wall is vertical
        elif wx1 == wx2:
            wall_x = wx1
            if abs(rg.x - wall_x) < 1 or abs(rg.x + rg.width - wall_x) < 1:
                return True
        
        return False
    
    def generate_finish_schedule(self, cas: CAS) -> ScheduleData:
        """Generate finish schedule."""
        headers = ["Room", "Floor", "Walls", "Ceiling", "Baseboard"]
        rows = []
        
        for room in cas.rooms:
            finishes = room.finishes
            rows.append([
                room.name,
                finishes.get("floor", "-"),
                finishes.get("wall", "-"),
                finishes.get("ceiling", "-"),
                finishes.get("baseboard", "-"),
            ])
        
        return ScheduleData(title="Finish Schedule", headers=headers, rows=rows)


def create_schedule_generator() -> ScheduleGenerator:
    return ScheduleGenerator()