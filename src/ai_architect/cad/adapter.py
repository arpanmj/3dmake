"""FreeCAD adapter for isolated process communication."""

from __future__ import annotations

import json
import subprocess
import threading
import time
import queue
from pathlib import Path
from typing import Any
from dataclasses import dataclass
from uuid import uuid4

from ..config.constants import (
    FREECAD_HEARTBEAT_INTERVAL_SECONDS,
    FREECAD_COMMAND_TIMEOUT_SECONDS,
    FREECAD_MAX_RESTARTS,
)
from ..core.entities import CAS, Rectangle2D, Point2D


@dataclass
class FCCommand:
    """FreeCAD command."""
    command_id: str
    method: str
    params: dict
    timestamp: float = 0.0


@dataclass
class FCResponse:
    """FreeCAD response."""
    command_id: str
    success: bool
    result: Any = None
    error: str | None = None


class FreeCADProcess:
    """Manages FreeCAD subprocess with JSON-RPC communication."""
    
    def __init__(self, executable: str = "freecadcmd"):
        self.executable = executable
        self._process: subprocess.Popen | None = None
        self._request_queue: queue.Queue = queue.Queue()
        self._response_queue: queue.Queue = queue.Queue()
        self._reader_thread: threading.Thread | None = None
        self._writer_thread: threading.Thread | None = None
        self._heartbeat_thread: threading.Thread | None = None
        self._running = False
        self._restart_count = 0
        self._last_heartbeat = time.time()
        self._pending_requests: dict[str, queue.Queue] = {}
    
    def start(self) -> bool:
        """Start FreeCAD subprocess."""
        if self._running:
            return True
        
        try:
            self._process = subprocess.Popen(
                [self.executable, "-c", "import freecad_ipc; freecad_ipc.run()"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError:
            # Try alternative
            try:
                self._process = subprocess.Popen(
                    ["freecad", "-c", "import freecad_ipc; freecad_ipc.run()"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
            except FileNotFoundError:
                return False
        
        self._running = True
        self._restart_count = 0
        
        # Start communication threads
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._writer_thread = threading.Thread(target=self._write_loop, daemon=True)
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        
        self._reader_thread.start()
        self._writer_thread.start()
        self._heartbeat_thread.start()
        
        # Wait for ready signal
        time.sleep(2)
        return self.health_check()
    
    def stop(self) -> None:
        """Stop FreeCAD subprocess."""
        self._running = False
        
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
    
    def restart(self) -> bool:
        """Restart FreeCAD process."""
        self.stop()
        self._restart_count += 1
        if self._restart_count > FREECAD_MAX_RESTARTS:
            return False
        return self.start()
    
    def health_check(self) -> bool:
        """Check if FreeCAD process is responsive."""
        try:
            response = self.send_command("health_check", {}, timeout=5)
            return response.success
        except Exception:
            return False
    
    def send_command(self, method: str, params: dict, timeout: float = FREECAD_COMMAND_TIMEOUT_SECONDS) -> FCResponse:
        """Send command to FreeCAD and wait for response."""
        if not self._running:
            raise RuntimeError("FreeCAD process not running")
        
        command_id = str(uuid4())
        response_queue: queue.Queue = queue.Queue()
        self._pending_requests[command_id] = response_queue
        
        command = FCCommand(
            command_id=command_id,
            method=method,
            params=params,
            timestamp=time.time(),
        )
        
        self._request_queue.put(command)
        
        try:
            response = response_queue.get(timeout=timeout)
            return response
        except queue.Empty:
            raise TimeoutError(f"Command {method} timed out after {timeout}s")
        finally:
            self._pending_requests.pop(command_id, None)
    
    def _read_loop(self) -> None:
        """Read responses from FreeCAD stdout."""
        while self._running and self._process and self._process.stdout:
            try:
                line = self._process.stdout.readline()
                if not line:
                    break
                
                line = line.strip()
                if not line:
                    continue
                
                try:
                    data = json.loads(line)
                    if "command_id" in data:
                        # Response to our command
                        cmd_id = data["command_id"]
                        if cmd_id in self._pending_requests:
                            response = FCResponse(
                                command_id=data["command_id"],
                                success=data.get("success", False),
                                result=data.get("result"),
                                error=data.get("error"),
                            )
                            self._pending_requests[cmd_id].put(response)
                    elif data.get("method") == "heartbeat":
                        # Heartbeat from FreeCAD
                        self._last_heartbeat = time.time()
                except json.JSONDecodeError:
                    continue
            except Exception:
                break
    
    def _write_loop(self) -> None:
        """Write commands to FreeCAD stdin."""
        while self._running and self._process and self._process.stdin:
            try:
                command = self._request_queue.get(timeout=0.1)
                if command is None:
                    break
                
                data = {
                    "id": command.command_id,
                    "method": command.method,
                    "params": command.params,
                }
                json_str = json.dumps(data)
                self._process.stdin.write(json_str + "\n")
                self._process.stdin.flush()
            except queue.Empty:
                continue
            except Exception:
                break
    
    def _heartbeat_loop(self) -> None:
        """Send periodic heartbeats."""
        while self._running:
            time.sleep(FREECAD_HEARTBEAT_INTERVAL_SECONDS)
            if self._running:
                try:
                    self._request_queue.put(FCCommand(
                        command_id=str(uuid4()),
                        method="heartbeat",
                        params={},
                    ))
                except Exception:
                    pass
                
                # Check if heartbeat received
                if time.time() - self._last_heartbeat > FREECAD_HEARTBEAT_INTERVAL_SECONDS * 3:
                    # Process may be dead
                    self._running = False


class FreeCADAdapter:
    """High-level adapter for FreeCAD operations."""
    
    def __init__(self, executable: str = "freecadcmd"):
        self.process = FreeCADProcess(executable)
        self._document_name: str | None = None
    
    def __enter__(self) -> "FreeCADAdapter":
        if not self.process.start():
            raise RuntimeError("Failed to start FreeCAD process")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.process.stop()
    
    def create_document(self, name: str = "AIArchitect") -> bool:
        """Create new FreeCAD document."""
        response = self.process.send_command("create_document", {"name": name})
        if response.success:
            self._document_name = name
        return response.success
    
    def save_document(self, filepath: Path) -> bool:
        """Save document to FCStd file."""
        response = self.process.send_command("save_document", {
            "filepath": str(filepath),
        })
        return response.success
    
    def close_document(self) -> bool:
        """Close current document."""
        response = self.process.send_command("close_document", {})
        self._document_name = None
        return response.success
    
    def create_building(self, cas: CAS) -> bool:
        """Create complete building from CAS."""
        # Convert CAS to FreeCAD commands
        building_data = self._cas_to_freecad_data(cas)
        response = self.process.send_command("create_building", building_data)
        return response.success
    
    def _cas_to_freecad_data(self, cas: CAS) -> dict:
        """Convert CAS to FreeCAD-compatible data structure."""
        if not cas.buildings:
            return {}
        
        building = cas.buildings[0]
        floors_data = []
        
        for floor in cas.floors:
            if floor.building_id != building.id:
                continue
            
            rooms_data = []
            for room in cas.rooms:
                if room.floor_id != floor.id:
                    continue
                
                rooms_data.append({
                    "id": room.id,
                    "name": room.name,
                    "type": room.room_type,
                    "x": room.geometry.x,
                    "y": room.geometry.y,
                    "width": room.geometry.width,
                    "height": room.geometry.height,
                    "orientation": room.geometry.orientation,
                })
            
            walls_data = []
            for wall in cas.walls:
                if wall.floor_id != floor.id:
                    continue
                
                walls_data.append({
                    "id": wall.id,
                    "type": wall.wall_type,
                    "start_x": wall.start.x,
                    "start_y": wall.start.y,
                    "end_x": wall.end.x,
                    "end_y": wall.end.y,
                    "thickness": wall.thickness_mm,
                    "height": wall.height_mm,
                    "material": wall.material,
                })
            
            openings_data = []
            for opening in cas.openings:
                wall = next((w for w in cas.walls if w.id == opening.wall_id), None)
                if wall and wall.floor_id == floor.id:
                    openings_data.append({
                        "id": opening.id,
                        "wall_id": opening.wall_id,
                        "type": opening.opening_type.value,
                        "position": opening.position_along_wall,
                        "width": opening.width_mm,
                        "height": opening.height_mm,
                    })
            
            floors_data.append({
                "level": floor.level,
                "name": floor.name,
                "height": floor.height_mm,
                "rooms": rooms_data,
                "walls": walls_data,
                "openings": openings_data,
            })
        
        return {
            "building": {
                "name": building.name,
                "footprint": {
                    "x": building.footprint.x,
                    "y": building.footprint.y,
                    "width": building.footprint.width,
                    "height": building.footprint.height,
                },
                "floors": floors_data,
            }
        }
    
    def get_geometry(self, object_ids: list[str]) -> dict:
        """Get geometry data for objects."""
        response = self.process.send_command("get_geometry", {"object_ids": object_ids})
        return response.result if response.success else {}
    
    def verify_geometry(self, cas: CAS) -> tuple[bool, list[str]]:
        """Verify FreeCAD geometry matches CAS."""
        response = self.process.send_command("verify_geometry", self._cas_to_freecad_data(cas))
        if response.success:
            return response.result.get("valid", False), response.result.get("errors", [])
        return False, [response.error or "Verification failed"]


def create_freecad_adapter(executable: str = "freecadcmd") -> FreeCADAdapter:
    """Factory for FreeCAD adapter."""
    return FreeCADAdapter(executable)