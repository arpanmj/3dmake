"""AI architectural proposal generation pipeline."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from ..core.entities import CAS, RequirementEntity
from ..core.cas import CASManager
from ..requirements.manager import RequirementsManager
from ..requirements.extractor import RequirementExtractor, ExtractionResult, MockRequirementExtractor
from ..ai.providers import AIProvider
from ..ai.privacy import get_privacy_manager
from .mock import MockAIProvider


@dataclass
class ArchitecturalProposal:
    """Complete architectural proposal from AI."""
    proposal_id: str
    revision_id: str
    title: str
    description: str
    concept_images: list[str] = field(default_factory=list)  # Paths or URLs
    floor_plan_suggestions: list[dict] = field(default_factory=list)
    material_recommendations: dict[str, str] = field(default_factory=dict)
    lighting_concepts: list[str] = field(default_factory=list)
    style_notes: str = ""
    sustainability_notes: str = ""
    cost_estimate: float | None = None
    confidence: float = 0.0
    ai_provider: str = ""
    ai_model: str = ""
    generated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    provenance: dict = field(default_factory=dict)  # Request/response hashes


@dataclass
class ProposalRequest:
    """Request for proposal generation."""
    revision_id: str
    natural_language: str
    requirements: list[RequirementEntity]
    cas: CAS | None = None
    preferred_style: str | None = None
    constraints: dict[str, Any] = field(default_factory=dict)


class ProposalGenerator:
    """Generates architectural proposals using AI."""
    
    def __init__(self, provider: AIProvider | None = None, 
                 extractor: RequirementExtractor | None = None):
        self.provider = provider or MockAIProvider()
        self.extractor = extractor or MockRequirementExtractor()
        self.privacy = get_privacy_manager()
        self.cas_manager = CASManager()
    
    def generate_proposal(self, request: ProposalRequest) -> ArchitecturalProposal:
        """Generate complete architectural proposal."""
        proposal_id = str(uuid4())
        
        # Step 1: Extract/clarify requirements if natural language provided
        if request.natural_language:
            extraction = self.extractor.extract(request.natural_language, {
                "project_id": request.revision_id,
                "existing_requirements": [r.model_dump() for r in request.requirements],
            })
            # Merge with existing requirements
            all_requirements = request.requirements + extraction.entities
        else:
            all_requirements = request.requirements
            extraction = None
        
        # Step 2: Build proposal prompt
        prompt = self._build_proposal_prompt(request, all_requirements, extraction)
        
        # Step 3: Log request for privacy
        request_id = self.privacy.log_request(self.provider.provider_name, self.provider.model_name, prompt)
        
        # Step 4: Call AI provider
        try:
            import time
            start = time.time()
            response = self.provider.complete(prompt, self._get_proposal_schema())
            duration_ms = int((time.time() - start) * 1000)
            
            response_str = response.model_dump_json() if hasattr(response, 'model_dump_json') else str(response)
            self.privacy.log_response(request_id, response_str, duration_ms, success=True)
            
        except Exception as e:
            self.privacy.log_response(request_id, None, 0, success=False, error=str(e))
            # Fallback to mock
            response = self._generate_mock_proposal(request, all_requirements)
        
        # Step 5: Parse response into proposal
        proposal = self._parse_proposal_response(proposal_id, request.revision_id, response, request)
        
        # Step 6: Record provenance
        proposal.provenance = {
            "request_id": request_id,
            "extraction_confidence": extraction.confidence if extraction else 1.0,
            "provider": self.provider.provider_name,
            "model": self.provider.model_name,
        }
        
        return proposal
    
    def _build_proposal_prompt(self, request: ProposalRequest, 
                               requirements: list[RequirementEntity],
                               extraction: ExtractionResult | None) -> str:
        """Build prompt for proposal generation."""
        req_summary = "\n".join([
            f"- {r.requirement_type.value}: {r.description} ({r.classification.value})"
            for r in requirements
        ])
        
        cas_info = ""
        if request.cas:
            cas_info = f"""
Building: {len(request.cas.buildings)} building(s)
Floors: {len(request.cas.floors)}
Rooms: {len(request.cas.rooms)} ({', '.join(set(r.room_type for r in request.cas.rooms))})
Walls: {len(request.cas.walls)}
"""
        
        return f"""Generate an architectural proposal for the following requirements.

Project Revision: {request.revision_id}
Preferred Style: {request.preferred_style or "Not specified"}

Requirements:
{req_summary}

Existing CAS:{cas_info}

Extraction Notes: {extraction.raw_response if extraction else "No NL extraction"}

Generate a proposal with:
1. Title and description
2. Floor plan arrangement suggestions (room positions, adjacencies)
3. Material and finish recommendations
4. Lighting concepts
5. Style notes
6. Sustainability considerations
7. Rough cost estimate (if budget requirements provided)
8. Concept image prompts for visualization

Return structured JSON matching the proposal schema."""
    
    def _get_proposal_schema(self) -> dict:
        """Get JSON schema for proposal response."""
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "floor_plan_suggestions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "room_id": {"type": "string"},
                            "position": {"type": "object"},
                            "dimensions": {"type": "object"},
                            "orientation": {"type": "integer"},
                            "rationale": {"type": "string"},
                        },
                    },
                },
                "material_recommendations": {"type": "object"},
                "lighting_concepts": {"type": "array", "items": {"type": "string"}},
                "style_notes": {"type": "string"},
                "sustainability_notes": {"type": "string"},
                "cost_estimate": {"type": "number"},
                "concept_prompts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "description", "floor_plan_suggestions"],
        }
    
    def _parse_proposal_response(self, proposal_id: str, revision_id: str,
                                 response: Any, request: ProposalRequest) -> ArchitecturalProposal:
        """Parse AI response into ArchitecturalProposal."""
        if hasattr(response, 'model_dump'):
            data = response.model_dump()
        elif isinstance(response, dict):
            data = response
        else:
            data = {}
        
        return ArchitecturalProposal(
            proposal_id=proposal_id,
            revision_id=revision_id,
            title=data.get("title", "AI Architectural Proposal"),
            description=data.get("description", ""),
            floor_plan_suggestions=data.get("floor_plan_suggestions", []),
            material_recommendations=data.get("material_recommendations", {}),
            lighting_concepts=data.get("lighting_concepts", []),
            style_notes=data.get("style_notes", ""),
            sustainability_notes=data.get("sustainability_notes", ""),
            cost_estimate=data.get("cost_estimate"),
            concept_images=data.get("concept_prompts", []),
            confidence=data.get("confidence", 0.8),
            ai_provider=self.provider.provider_name,
            ai_model=self.provider.model_name,
        )
    
    def _generate_mock_proposal(self, request: ProposalRequest, 
                                requirements: list[RequirementEntity]) -> Any:
        """Generate mock proposal when AI unavailable."""
        from types import SimpleNamespace
        return SimpleNamespace(
            model_dump=lambda: {
                "title": "Mock Architectural Proposal",
                "description": "Generated offline using mock provider",
                "floor_plan_suggestions": [
                    {"room_id": r.id, "rationale": "Mock placement"}
                    for r in requirements if r.requirement_type.value == "room"
                ],
                "material_recommendations": {"floor": "wood", "walls": "painted"},
                "lighting_concepts": ["Natural daylighting", "LED ambient"],
                "style_notes": "Modern minimalist",
                "sustainability_notes": "Passive solar design",
                "cost_estimate": 150000,
                "concept_prompts": ["Exterior view", "Interior living room"],
            }
        )


class ProposalValidator:
    """Validates AI proposals against requirements and capabilities."""
    
    def __init__(self, requirements_validator: Any = None):
        self.requirements_validator = requirements_validator
    
    def validate(self, proposal: ArchitecturalProposal, 
                 requirements: list[RequirementEntity],
                 cas: CAS | None = None) -> tuple[bool, list[str]]:
        """Validate proposal against requirements."""
        errors = []
        warnings = []
        
        # Check all mandatory requirements addressed
        mandatory_reqs = [r for r in requirements if r.classification.value == "mandatory"]
        for req in mandatory_reqs:
            if not self._requirement_addressed(req, proposal):
                errors.append(f"Mandatory requirement not addressed: {req.description}")
        
        # Check floor plan suggestions validity
        for suggestion in proposal.floor_plan_suggestions:
            if "position" not in suggestion or "dimensions" not in suggestion:
                warnings.append(f"Incomplete floor plan suggestion for {suggestion.get('room_id', 'unknown')}")
        
        # Check cost estimate against budget
        budget_reqs = [r for r in requirements if r.requirement_type.value == "budget"]
        if budget_reqs and proposal.cost_estimate:
            budget = budget_reqs[0].parameters
            max_budget = budget.get("max_budget")
            if max_budget and proposal.cost_estimate > max_budget * 1.2:
                warnings.append(f"Cost estimate ({proposal.cost_estimate}) exceeds budget ({max_budget}) by >20%")
        
        return len(errors) == 0, errors + warnings
    
    def _requirement_addressed(self, req: RequirementEntity, proposal: ArchitecturalProposal) -> bool:
        """Check if a requirement is addressed in the proposal."""
        # Simplified check
        req_type = req.requirement_type.value
        
        if req_type == "room":
            return any(s.get("room_id") == req.id for s in proposal.floor_plan_suggestions)
        elif req_type == "style":
            return bool(proposal.style_notes)
        elif req_type == "budget":
            return proposal.cost_estimate is not None
        
        return True  # Default to addressed


class ProposalReviewer:
    """Manages user review and approval of proposals."""
    
    def __init__(self):
        self.pending_proposals: dict[str, ArchitecturalProposal] = {}
        self.review_history: list[dict] = []
    
    def submit_for_review(self, proposal: ArchitecturalProposal) -> str:
        """Submit proposal for user review."""
        self.pending_proposals[proposal.proposal_id] = proposal
        return proposal.proposal_id
    
    def get_pending(self) -> list[ArchitecturalProposal]:
        """Get all pending proposals."""
        return list(self.pending_proposals.values())
    
    def approve(self, proposal_id: str, user_id: str, modifications: dict | None = None) -> bool:
        """Approve a proposal."""
        if proposal_id not in self.pending_proposals:
            return False
        
        proposal = self.pending_proposals.pop(proposal_id)
        self.review_history.append({
            "proposal_id": proposal_id,
            "action": "approved",
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "modifications": modifications,
        })
        return True
    
    def reject(self, proposal_id: str, user_id: str, reason: str) -> bool:
        """Reject a proposal."""
        if proposal_id not in self.pending_proposals:
            return False
        
        proposal = self.pending_proposals.pop(proposal_id)
        self.review_history.append({
            "proposal_id": proposal_id,
            "action": "rejected",
            "user_id": user_id,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        })
        return True
    
    def request_modification(self, proposal_id: str, user_id: str, 
                             modifications: dict) -> bool:
        """Request modifications to a proposal."""
        if proposal_id not in self.pending_proposals:
            return False
        
        self.review_history.append({
            "proposal_id": proposal_id,
            "action": "modification_requested",
            "user_id": user_id,
            "modifications": modifications,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        })
        return True