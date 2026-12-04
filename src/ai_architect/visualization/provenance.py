"""Visualization provenance tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from uuid import uuid4

from .prompts import VisualizationPrompt, VisualizationType
from .providers import VisualizationResult


@dataclass
class VisualizationProvenance:
    """Complete provenance record for a visualization."""
    provenance_id: str = field(default_factory=lambda: str(uuid4()))
    visualization_id: str = ""
    revision_id: str = ""
    prompt: VisualizationPrompt | None = None
    result: VisualizationResult | None = None
    provider: str = ""
    model: str = ""
    generated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    parameters: dict[str, Any] = field(default_factory=dict)
    revision_cas_hash: str = ""
    revision_cgs_hash: str = ""
    approval_status: str = "pending"  # pending, approved, rejected
    notes: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "provenance_id": self.provenance_id,
            "visualization_id": self.visualization_id,
            "revision_id": self.revision_id,
            "provider": self.provider,
            "model": self.model,
            "generated_at": self.generated_at,
            "parameters": self.parameters,
            "revision_cas_hash": self.revision_cas_hash,
            "revision_cgs_hash": self.revision_cgs_hash,
            "approval_status": self.approval_status,
            "notes": self.notes,
        }


class ProvenanceManager:
    """Manages visualization provenance records."""
    
    def __init__(self):
        self._records: dict[str, VisualizationProvenance] = {}
    
    def record_generation(self, revision_id: str, prompt: VisualizationPrompt,
                          result: VisualizationResult, provider: str, model: str,
                          cas_hash: str, cgs_hash: str | None) -> VisualizationProvenance:
        """Record a visualization generation."""
        provenance = VisualizationProvenance(
            visualization_id=result.result_id,
            revision_id=revision_id,
            prompt=prompt,
            result=result,
            provider=provider,
            model=model,
            parameters=prompt.parameters,
            revision_cas_hash=cas_hash,
            revision_cgs_hash=cgs_hash or "",
        )
        
        self._records[provenance.provenance_id] = provenance
        return provenance
    
    def get_provenance(self, provenance_id: str) -> VisualizationProvenance | None:
        return self._records.get(provenance_id)
    
    def get_for_revision(self, revision_id: str) -> list[VisualizationProvenance]:
        return [p for p in self._records.values() if p.revision_id == revision_id]
    
    def get_for_visualization(self, visualization_id: str) -> VisualizationProvenance | None:
        for p in self._records.values():
            if p.visualization_id == visualization_id:
                return p
        return None
    
    def update_approval(self, provenance_id: str, status: str, notes: str = "") -> bool:
        """Update approval status."""
        if provenance_id in self._records:
            self._records[provenance_id].approval_status = status
            self._records[provenance_id].notes = notes
            return True
        return False
    
    def list_all(self) -> list[VisualizationProvenance]:
        return list(self._records.values())
    
    def export_provenance(self, provenance_id: str) -> dict | None:
        """Export provenance for external review."""
        prov = self.get_provenance(provenance_id)
        if not prov:
            return None
        return prov.to_dict()


class VisualizationTracker:
    """Tracks visualization-to-revision relationships."""
    
    def __init__(self, provenance_manager: ProvenanceManager):
        self.provenance = provenance_manager
    
    def track_generation(self, revision_id: str, cas_hash: str, cgs_hash: str | None,
                        prompt: VisualizationPrompt, result: VisualizationResult,
                        provider: str, model: str) -> VisualizationProvenance:
        """Track a new visualization generation."""
        return self.provenance.record_generation(
            revision_id, prompt, result, provider, model, cas_hash, cgs_hash
        )
    
    def get_visualizations_for_revision(self, revision_id: str) -> list[VisualizationProvenance]:
        """Get all visualizations for a revision."""
        return self.provenance.get_for_revision(revision_id)
    
    def get_latest_visualizations(self, revision_id: str, 
                                  viz_type: VisualizationType | None = None,
                                  limit: int = 10) -> list[VisualizationProvenance]:
        """Get latest visualizations for revision."""
        all_vis = self.get_visualizations_for_revision(revision_id)
        
        if viz_type:
            all_vis = [v for v in all_vis if v.prompt and v.prompt.visualization_type == viz_type]
        
        all_vis.sort(key=lambda v: v.generated_at, reverse=True)
        return all_vis[:limit]
    
    def check_visualization_currency(self, revision_id: str, 
                                     current_cas_hash: str, current_cgs_hash: str | None) -> list[str]:
        """Check which visualizations are stale."""
        stale = []
        for prov in self.get_visualizations_for_revision(revision_id):
            if prov.revision_cas_hash != current_cas_hash:
                stale.append(prov.visualization_id)
            elif prov.revision_cgs_hash and current_cgs_hash and prov.revision_cgs_hash != current_cgs_hash:
                stale.append(prov.visualization_id)
        return stale


def create_provenance_manager() -> ProvenanceManager:
    return ProvenanceManager()


def create_visualization_tracker(provenance_manager: ProvenanceManager) -> VisualizationTracker:
    return VisualizationTracker(provenance_manager)