"""ChangeSet management for atomic edits."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from uuid import uuid4
from enum import Enum

from ..core.entities import CAS
from ..config.constants import EditMode
from .commands import EditCommand, create_command


class ChangeSetStatus(str, Enum):
    """ChangeSet status."""
    DRAFT = "draft"
    VALIDATING = "validating"
    VALIDATED = "validated"
    APPLYING = "applying"
    APPLIED = "applied"
    REVERTED = "reverted"
    FAILED = "failed"


@dataclass
class ChangeSet:
    """Atomic set of edit commands."""
    changeset_id: str = field(default_factory=lambda: str(uuid4()))
    revision_id: str = ""
    mode: EditMode = EditMode.SUGGESTED_EDIT
    commands: list[EditCommand] = field(default_factory=list)
    status: ChangeSetStatus = ChangeSetStatus.DRAFT
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    applied_at: str | None = None
    reverted_at: str | None = None
    validation_errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def add_command(self, command: EditCommand) -> None:
        """Add command to changeset."""
        command.revision_id = self.revision_id
        self.commands.append(command)
    
    def add_command_by_type(self, command_type: str, **kwargs) -> EditCommand:
        """Create and add command by type."""
        command = create_command(command_type, **kwargs)
        self.add_command(command)
        return command
    
    def validate(self, cas: CAS, validator: Any = None) -> tuple[bool, list[str]]:
        """Validate all commands can be applied."""
        self.status = ChangeSetStatus.VALIDATING
        errors = []
        
        # Check each command
        for cmd in self.commands:
            can_exec, reason = cmd.can_execute(cas, self.mode)
            if not can_exec:
                errors.append(f"Command {cmd.command_type} on {cmd.target_id}: {reason}")
        
        # Run custom validator if provided
        if validator:
            try:
                valid, val_errors = validator.validate(cas)
                if not valid:
                    errors.extend(val_errors)
            except Exception as e:
                errors.append(f"Validator error: {e}")
        
        self.validation_errors = errors
        if errors:
            self.status = ChangeSetStatus.FAILED
            return False, errors
        
        self.status = ChangeSetStatus.VALIDATED
        return True, []
    
    def apply(self, cas: CAS) -> tuple[bool, list[str]]:
        """Apply all commands atomically."""
        if self.status != ChangeSetStatus.VALIDATED:
            return False, ["ChangeSet not validated"]
        
        self.status = ChangeSetStatus.APPLYING
        errors = []
        
        # Execute all commands
        for cmd in self.commands:
            success, cmd_errors = cmd.execute(cas)
            if not success:
                errors.extend(cmd_errors)
                # Revert already applied commands
                self._revert_applied(cas, self.commands.index(cmd))
                self.status = ChangeSetStatus.FAILED
                return False, errors
        
        self.status = ChangeSetStatus.APPLIED
        self.applied_at = datetime.utcnow().isoformat() + "Z"
        return True, []
    
    def revert(self, cas: CAS) -> tuple[bool, list[str]]:
        """Revert all commands in reverse order."""
        if self.status not in [ChangeSetStatus.APPLIED, ChangeSetStatus.FAILED]:
            return False, ["ChangeSet not applied"]
        
        errors = []
        for cmd in reversed(self.commands):
            if cmd.status == CommandStatus.COMPLETED:
                success, cmd_errors = cmd.revert(cas)
                if not success:
                    errors.extend(cmd_errors)
        
        self.status = ChangeSetStatus.REVERTED
        self.reverted_at = datetime.utcnow().isoformat() + "Z"
        return len(errors) == 0, errors
    
    def _revert_applied(self, cas: CAS, up_to_index: int) -> None:
        """Revert commands up to index (exclusive)."""
        for cmd in reversed(self.commands[:up_to_index]):
            if cmd.status == CommandStatus.COMPLETED:
                cmd.revert(cas)


@dataclass
class CommandStatus:
    """Status of a command execution."""
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVERTED = "reverted"