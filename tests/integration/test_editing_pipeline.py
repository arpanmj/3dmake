"""Integration tests for editing pipeline."""

import pytest
from datetime import datetime
from uuid import uuid4
from copy import deepcopy

from ai_architect.editing.commands import (
    MoveRoomCommand, ResizeRoomCommand, MoveWallCommand, ResizeWallCommand,
    ChangeWallThicknessCommand, MoveOpeningCommand, ResizeOpeningCommand,
    create_command
)
from ai_architect.editing.changeset import ChangeSet, ChangeSetStatus
from ai_architect.editing.modes import EditMode, PinType, Pin, EditModeBehavior, EditContext
from ai_architect.editing.dependency import (
    DependencyGraph, build_dependency_graph, analyze_edit_impact,
    find_conflicts, compute_edit_order
)
from ai_architect.editing.history import EditHistory, HistoryEntry, DraftCheckpoint, DraftManager
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity,
    OpeningEntity, Rectangle2D, Point2D, EntityType, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity,
    OpeningEntity, Rectangle2D, Point2D, EntityType, OpeningType
)
from ai_architect.core.cas import CASManager
from ai_architect.editing.commands import (
    MoveRoomCommand, ResizeRoomCommand, MoveWallCommand, ResizeWallCommand,
    ChangeWallThicknessCommand, MoveOpeningCommand, ResizeOpeningCommand,
    EditCommand
)
from ai_architect.editing.changeset import ChangeSet, ChangeSetStatus
from ai_architect.editing.modes import EditMode, PinType, Pin, EditModeBehavior
from ai_architect.editing.dependency import (
    DependencyGraph, build_dependency_graph, analyze_edit_impact,
    find_conflicts, compute_edit_order
)
from ai_architect.editing.history import EditHistory, HistoryEntry, DraftCheckpoint, DraftManager
from ai_architect.validation.engine import ValidationContext, create_default_engine


def _create_test_cas():
    """Create a test CAS with building, floor, and rooms."""
    cas_manager = CASManager()
    cas = cas_manager.create_new_project("Test")
    
    building = BuildingEntity(
        id="b1", entity_type="building", revision_id="test",
        project_id=cas.project.id, name="Test Building",
        footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
    )
    cas.buildings.append(building)
    
    floor = FloorEntity(
        id="f1", entity_type="floor", revision_id="test",
        building_id=building.id, level=0, name="Ground Floor",
        height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=30000, height=20000)
    )
    cas.floors.append(floor)
    
    return cas, floor


class TestCompleteEditingWorkflow:
    """Test complete editing workflow from command to validation."""

    def test_move_room_workflow(self):
        """Test complete move room workflow."""
        cas, floor = _create_test_cas()
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        )
        cas.rooms.append(room)
        
        # Create and execute command
        command = MoveRoomCommand(
            target_id="r1", revision_id="test",
            new_x=2000, new_y=2000
        )
        
        success, errors = command.execute(cas)
        assert success
        assert cas.rooms[0].geometry.x == 2000
        assert cas.rooms[0].geometry.y == 2000
        
        # Verify with validation
        from ai_architect.validation.engine import create_default_engine
        engine = create_default_engine()
        context = ValidationContext(cas=cas)
        report = engine.validate_revision("test_rev", cas, None, scope="STANDARD")
        
        # Should pass basic validation
        assert any(r.status.value in ["pass", "warning"] for r in report.results)

    def test_complete_changeset_workflow(self):
        """Test complete changeset workflow: create -> validate -> apply -> revert."""
        cas, floor = _create_test_cas()
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        )
        cas.rooms.append(room)
        
        # Create changeset
        changeset = ChangeSet(revision_id="rev-1", mode=EditMode.SUGGESTED_EDIT)
        changeset.add_command_by_type("move_room", target_id="r1", revision_id="test", new_x=2000, new_y=2000)
        changeset.add_command_by_type("resize_room", target_id="r1", revision_id="test", new_width=6000, new_height=5000)
        
        # Validate
        from ai_architect.validation.engine import create_default_engine
        engine = create_default_engine()
        context = ValidationContext(cas=cas)
        
        success, errors = changeset.validate(cas)
        assert success
        
        # Apply
        success, errors = changeset.apply(cas)
        assert success
        assert changeset.status == "applied"
        assert cas.rooms[0].geometry.x == 2000
        assert cas.rooms[0].geometry.y == 2000
        assert cas.rooms[0].geometry.width == 6000
        assert cas.rooms[0].geometry.height == 5000
        
        # Revert
        success, errors = changeset.revert(cas)
        assert success
        assert changeset.status == "reverted"
        assert cas.rooms[0].geometry.x == 1000
        assert cas.rooms[0].geometry.y == 1000
        assert cas.rooms[0].geometry.width == 5000
        assert cas.rooms[0].geometry.height == 4000

    def test_changeset_with_conflicts(self):
        """Test changeset detects conflicts."""
        cas, floor = _create_test_cas()
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=1000, y=1000, width=5000, height=4000)
        )
        cas.rooms.append(room)
        
        # Two commands on same target
        changeset = ChangeSet(revision_id="rev-1", mode=EditMode.SUGGESTED_EDIT)
        changeset.add_command_by_type("move_room", target_id="r1", revision_id="test", new_x=100, new_y=200)
        changeset.add_command_by_type("resize_room", target_id="r1", revision_id="test", new_width=6000)
        
        # Should detect conflict
        from ai_architect.editing.dependency import find_conflicts, build_dependency_graph
        dep_graph = build_dependency_graph(cas)
        conflicts = find_conflicts(changeset.commands, cas, dep_graph)
        
        assert len(conflicts) > 0
        assert any(c[2] == "same_target" for c in conflicts)

    def test_edit_mode_behavior(self):
        """Test different edit modes."""
        cas = CASManager().create_new_project("Test")
        
        # Add a pinned room
        pins = [Pin(entity_id="r1", entity_type="room", pin_type="user_pinned", reason="User pinned")]
        
        # PINNED_EDIT - cannot edit pinned
        can_edit, reason = EditModeBehavior.can_modify_entity(cas, "r1", "room", EditMode.PINNED_EDIT, pins)
        assert not can_edit
        assert "pinned" in reason.lower()
        
        # SUGGESTED_EDIT - can edit pinned
        can_edit, reason = EditModeBehavior.can_modify_entity(cas, "r1", "room", EditMode.SUGGESTED_EDIT, pins)
        assert can_edit
        
        # VALIDATE_ONLY - cannot edit
        can_edit, reason = EditModeBehavior.can_modify_entity(cas, "r1", "room", EditMode.VALIDATE_ONLY, [])
        assert not can_edit
        
        # REDESIGN - can edit pinned
        can_edit, reason = EditModeBehavior.can_modify_entity(cas, "r1", "room", EditMode.REDESIGN, pins)
        assert can_edit

    def test_dependency_analysis(self):
        """Test dependency analysis for edits."""
        cas, floor = _create_test_cas()
        
        room1 = RoomEntity(id="r1", entity_type="room", revision_id="test", floor_id=floor.id, name="Living", room_type="living", geometry=Rectangle2D(x=0, y=0, width=5000, height=4000), required_adjacencies=["r2"])
        room2 = RoomEntity(id="r2", entity_type="room", revision_id="test", floor_id=floor.id, name="Kitchen", room_type="kitchen", geometry=Rectangle2D(x=5000, y=0, width=4000, height=4000))
        cas.rooms.extend([room1, room2])
        
        # Add adjacency relationship
        from ai_architect.core.entities import RelationshipEntity
        rel = RelationshipEntity(id="rel1", entity_type="relationship", revision_id="test", relationship_type="adjacency", source_id="r1", target_id="r2")
        cas.relationships.append(rel)
        
        dep_graph = build_dependency_graph(cas)
        
        # r1 depends on r2 (via adjacency)
        assert "r2" in dep_graph.get_dependencies("r1")
        
        # Analyze impact of moving r1
        from ai_architect.editing.commands import MoveRoomCommand
        command = MoveRoomCommand(target_id="r1", revision_id="test", new_x=1000)
        direct, indirect = analyze_edit_impact(command, cas, dep_graph)
        
        assert "r1" in direct
        # r2 depends on r1 via adjacency
        assert "r2" in indirect or "r2" in direct

    def test_conflict_detection(self):
        """Test conflict detection between commands."""
        cas, floor = _create_test_cas()
        
        room = RoomEntity(id="r1", entity_type="room", revision_id="test", floor_id=floor.id, name="Living", room_type="living", geometry=Rectangle2D(x=0, y=0, width=4000, height=4000))
        cas.rooms.append(room)
        
        cmd1 = MoveRoomCommand(target_id="r1", revision_id="test", new_x=100, new_y=200)
        cmd2 = ResizeRoomCommand(target_id="r1", revision_id="test", new_width=5000)
        
        conflicts = find_conflicts([cmd1, cmd2], cas, build_dependency_graph(cas))
        
        assert len(conflicts) == 1
        assert conflicts[0][2] == "same_target"

    def test_edit_order_computation(self):
        """Test computation of safe edit order."""
        cas = CASManager().create_new_project("Test")
        
        cmd1 = MoveRoomCommand(target_id="r1", revision_id="rev", new_x=100)
        cmd2 = MoveRoomCommand(target_id="r2", revision_id="rev", new_x=200)
        
        # r1 depends on r2
        dep_graph = DependencyGraph()
        dep_graph.add_dependency("r1", "r2")
        
        ordered = compute_edit_order([cmd1, cmd2], dep_graph)
        
        # r2 should come first (no dependencies)
        assert ordered[0].target_id == "r2"
        assert ordered[1].target_id == "r1"

    def test_undo_redo_workflow(self):
        """Test undo/redo functionality."""
        cas, floor = _create_test_cas()
        
        room = RoomEntity(
            id="r1", entity_type="room", revision_id="test",
            floor_id=floor.id, name="Living", room_type="living",
            geometry=Rectangle2D(x=0, y=0, width=4000, height=4000)
        )
        cas.rooms.append(room)
        
        history = EditHistory(max_history=10)
        changeset = ChangeSet(changeset_id="cs1", revision_id="rev-1", mode=EditMode.SUGGESTED_EDIT)
        changeset.add_command_by_type("move_room", target_id="r1", revision_id="rev-1", new_x=1000, new_y=1000)
        
        # Push to history FIRST (stores state BEFORE changes)
        entry = history.push(changeset, cas, "Move room")
        
        # Apply changeset
        success, errors = changeset.validate(cas)
        assert success
        success, errors = changeset.apply(cas)
        assert success
        
        # Undo
        success, new_cas, msg = history.undo(cas)
        assert success
        
        # Redo
        success, new_cas, msg = history.redo(cas)
        assert success

    def test_draft_checkpoint(self):
        """Test draft checkpoint creation and management."""
        cas, floor = _create_test_cas()
        
        draft_mgr = DraftManager()
        draft = draft_mgr.create_draft("rev-1", cas, "Draft 1")
        
        assert draft.checkpoint_id
        assert draft.name == "Draft 1"
        
        # Update draft
        from ai_architect.editing.changeset import ChangeSet
        changeset = ChangeSet(changeset_id="cs1", revision_id="rev-1", mode=EditMode.SUGGESTED_EDIT)
        
        success = draft_mgr.update_draft(draft.checkpoint_id, cas, changeset)
        assert success
        assert draft_mgr._drafts[draft.checkpoint_id].changeset == changeset
    
    def test_edit_context(self):
        """Test edit context for mode-aware editing."""
        cas = CASManager().create_new_project("Test")
        pins = [Pin(entity_id="r1", entity_type="room", pin_type=PinType.USER_PINNED, reason="User pinned")]
        
        context = EditContext(cas=cas, mode=EditMode.SUGGESTED_EDIT, pins=pins, revision_id="rev-1", user_id="user1")
        
        # Can edit unpinned
        can_edit, reason = context.can_edit("r2", "room")
        assert can_edit
        
        # Can edit pinned in SUGGESTED_EDIT
        can_edit, reason = context.can_edit("r1", "room")
        assert can_edit
        
        # Operations available
        ops = context.get_allowed_operations()
        assert "move" in ops
        assert "resize" in ops
        
        # Change to VALIDATE_ONLY
        context.mode = EditMode.VALIDATE_ONLY
        ops = context.get_allowed_operations()
        assert "validate" in ops
        assert "move" not in ops


if __name__ == "__main__":
    pytest.main([__file__, "-v"])