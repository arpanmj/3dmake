"""Tests for editing commands and changesets."""

import pytest
from datetime import datetime
from uuid import uuid4
from copy import deepcopy
from unittest.mock import Mock

from ai_architect.editing.commands import (
    MoveRoomCommand, ResizeRoomCommand, MoveWallCommand, ResizeWallCommand,
    ChangeWallThicknessCommand, MoveOpeningCommand, ResizeOpeningCommand,
    create_command, CommandStatus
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
from ai_architect.core.entities import (
    CAS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, WallEntity,
    OpeningEntity, Rectangle2D, Point2D, EntityType, OpeningType
)
from ai_architect.core.cas import CASManager
from unittest.mock import Mock