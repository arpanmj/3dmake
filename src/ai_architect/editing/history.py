"""Undo/redo history and draft checkpoints."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from uuid import uuid4
from copy import deepcopy

from ..core.entities import CAS
from .changeset import ChangeSet, ChangeSetStatus
from .commands import EditCommand


@dataclass
class HistoryEntry:
    """Single entry in edit history."""
    entry_id: str = field(default_factory=lambda: str(uuid4()))
    changeset_id: str = ""
    revision_id: str = ""
    description: str = ""
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    cas_snapshot: CAS | None = None  # Full CAS snapshot for undo
    is_checkpoint: bool = False


class EditHistory:
    """Manages edit history with undo/redo."""
    
    def __init__(self, max_history: int = 100):
        self.max_history = max_history
        self._history: list[HistoryEntry] = []
        self._current_index = -1  # Points to current state
        self._checkpoints: dict[str, HistoryEntry] = {}
    
    def push(self, changeset: ChangeSet, cas: CAS, description: str = "") -> HistoryEntry:
        """Push new history entry after applying changeset."""
        # Truncate future history if we're not at the end
        if self._current_index < len(self._history) - 1:
            self._history = self._history[:self._current_index + 1]
        
        entry = HistoryEntry(
            changeset_id=changeset.changeset_id,
            revision_id=changeset.revision_id,
            description=description or f"Edit: {len(changeset.commands)} commands",
            cas_snapshot=deepcopy(cas),
        )
        
        self._history.append(entry)
        self._current_index = len(self._history) - 1
        
        # Trim history
        if len(self._history) > self.max_history:
            self._history = self._history[-self.max_history:]
            self._current_index = len(self._history) - 1
        
        return entry
    
    def create_checkpoint(self, cas: CAS, name: str) -> str:
        """Create named checkpoint."""
        entry = HistoryEntry(
            revision_id=getattr(cas, 'revision_id', ''),
            description=f"Checkpoint: {name}",
            cas_snapshot=deepcopy(cas),
            is_checkpoint=True,
        )
        self._checkpoints[name] = entry
        return entry.entry_id
    
    def get_checkpoint(self, name: str) -> HistoryEntry | None:
        """Get checkpoint by name."""
        return self._checkpoints.get(name)
    
    def list_checkpoints(self) -> list[str]:
        """List all checkpoint names."""
        return list(self._checkpoints.keys())
    
    def undo(self, cas: CAS) -> tuple[bool, CAS | None, str]:
        """Undo last edit."""
        if self._current_index < 0:
            return False, None, "Nothing to undo"
        
        entry = self._history[self._current_index]
        self._current_index -= 1
        
        if entry.cas_snapshot:
            return True, deepcopy(entry.cas_snapshot), f"Undid: {entry.description}"
        return False, None, "No snapshot available"
    
    def redo(self, cas: CAS) -> tuple[bool, CAS | None, str]:
        """Redo last undone edit."""
        if self._current_index >= len(self._history) - 1:
            return False, None, "Nothing to redo"
        
        self._current_index += 1
        entry = self._history[self._current_index]
        
        if entry.cas_snapshot:
            return True, deepcopy(entry.cas_snapshot), f"Redid: {entry.description}"
        return False, None, "No snapshot available"
    
    def can_undo(self) -> bool:
        return self._current_index > 0
    
    def can_redo(self) -> bool:
        return self._current_index < len(self._history) - 1
    
    def get_history(self, limit: int = 20) -> list[HistoryEntry]:
        """Get recent history entries."""
        start = max(0, self._current_index - limit + 1)
        return self._history[start:self._current_index + 1]
    
    def get_current_entry(self) -> HistoryEntry | None:
        """Get current history entry."""
        if 0 <= self._current_index < len(self._history):
            return self._history[self._current_index]
        return None


@dataclass
class DraftCheckpoint:
    """Draft checkpoint for editing session."""
    checkpoint_id: str = field(default_factory=lambda: str(uuid4()))
    revision_id: str = ""
    cas: CAS = None
    changeset: ChangeSet | None = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    name: str = ""
    description: str = ""


class DraftManager:
    """Manages draft checkpoints during editing."""
    
    def __init__(self):
        self._drafts: dict[str, DraftCheckpoint] = {}
        self._current_draft: str | None = None
    
    def create_draft(self, revision_id: str, cas: CAS, 
                     name: str = "", description: str = "") -> DraftCheckpoint:
        """Create new draft from current state."""
        draft = DraftCheckpoint(
            revision_id=revision_id,
            cas=deepcopy(cas),
            name=name or f"Draft {len(self._drafts) + 1}",
            description=description,
        )
        self._drafts[draft.checkpoint_id] = draft
        self._current_draft = draft.checkpoint_id
        return draft
    
    def update_draft(self, draft_id: str, cas: CAS, 
                     changeset: ChangeSet | None = None) -> bool:
        """Update existing draft."""
        if draft_id not in self._drafts:
            return False
        
        draft = self._drafts[draft_id]
        draft.cas = deepcopy(cas)
        if changeset:
            draft.changeset = changeset
        return True
    
    def get_draft(self, draft_id: str) -> DraftCheckpoint | None:
        return self._drafts.get(draft_id)
    
    def get_current_draft(self) -> DraftCheckpoint | None:
        if self._current_draft:
            return self._drafts.get(self._current_draft)
        return None
    
    def list_drafts(self) -> list[DraftCheckpoint]:
        return list(self._drafts.values())
    
    def delete_draft(self, draft_id: str) -> bool:
        if draft_id in self._drafts:
            del self._drafts[draft_id]
            if self._current_draft == draft_id:
                self._current_draft = None
            return True
        return False
    
    def set_current_draft(self, draft_id: str) -> bool:
        if draft_id in self._drafts:
            self._current_draft = draft_id
            return True
        return False


def compare_revisions(cas1: CAS, cas2: CAS) -> dict[str, Any]:
    """Compare two CAS revisions."""
    from ..core.cas import diff_cas
    return diff_cas(cas1, cas2).model_dump()