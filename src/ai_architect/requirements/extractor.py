"""AI-based requirement extraction from natural language."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass
from abc import ABC, abstractmethod

from ..core.entities import RequirementEntity, RequirementClassification, RequirementType
from ..ai.providers import AIProvider
from ..ai.mock import MockAIProvider
from .models import (
    RequirementSet, PlotRequirementParams, BuildingRequirementParams,
    FloorRequirementParams, RoomRequirementParams, DimensionRequirementParams,
    OrientationRequirementParams, AccessRequirementParams, CirculationRequirementParams,
    BudgetRequirementParams, StyleRequirementParams, JurisdictionRequirementParams,
    RequirementFactory
)


@dataclass
class ExtractionResult:
    """Result of requirement extraction."""
    requirement_set: RequirementSet
    entities: list[RequirementEntity]
    confidence: float
    raw_response: str
    warnings: list[str] = None
    
    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []


class RequirementExtractor(ABC):
    """Abstract base for requirement extractors."""
    
    @abstractmethod
    def extract(self, natural_language: str, context: dict | None = None) -> ExtractionResult:
        """Extract requirements from natural language."""
        pass
    
    @abstractmethod
    def clarify(self, requirement_set: RequirementSet, questions: list[str]) -> RequirementSet:
        """Clarify ambiguous requirements through questions."""
        pass


class AIRequirementExtractor(RequirementExtractor):
    """AI-powered requirement extractor."""
    
    def __init__(self, provider: AIProvider):
        self.provider = provider
        self.factory = RequirementFactory()
    
    def extract(self, natural_language: str, context: dict | None = None) -> ExtractionResult:
        """Extract requirements using AI provider."""
        # Build prompt
        prompt = self._build_extraction_prompt(natural_language, context)
        
        # Define expected schema for structured output
        schema = self._get_extraction_schema()
        
        # Call AI provider
        response = self.provider.complete(prompt, schema)
        
        # Parse response into RequirementSet
        req_set = self._parse_response(response)
        
        # Convert to entities
        project_id = context.get("project_id", "unknown") if context else "unknown"
        entities = req_set.to_entities(project_id)
        
        return ExtractionResult(
            requirement_set=req_set,
            entities=entities,
            confidence=response.get("confidence", 0.8),
            raw_response=response.get("raw", ""),
            warnings=response.get("warnings", []),
        )
    
    def clarify(self, requirement_set: RequirementSet, questions: list[str]) -> RequirementSet:
        """Ask clarifying questions and update requirements."""
        prompt = self._build_clarification_prompt(requirement_set, questions)
        response = self.provider.complete(prompt, {"type": "object"})
        
        # Parse clarifications and update
        clarifications = response.get("clarifications", {})
        return self._apply_clarifications(requirement_set, clarifications)
    
    def _build_extraction_prompt(self, text: str, context: dict | None) -> str:
        """Build extraction prompt for AI."""
        return f"""Extract structured architectural requirements from the following natural language description.

Input: "{text}"

Context: {context or "None"}

Extract requirements in these categories:
1. Plot: area, frontage, depth, setbacks, orientation, access, topography
2. Building: floors, total area, type, style, structure
3. Floors: level, area, ceiling height, type
4. Rooms: type, area, dimensions, orientation, adjacencies, window/access needs
5. Dimensions: specific measurements with tolerances
6. Orientations: preferred directions for building/rooms
7. Access: connections between spaces
8. Circulation: corridors, travel distances, accessibility
9. Budget: min/max cost, currency
10. Style: architectural style name and parameters
11. Jurisdiction: regulatory jurisdiction code

Return JSON with requirement objects. Mark each as mandatory/preferred/optional.
Include confidence scores (0-1) for each extracted requirement.
Flag ambiguous or incomplete requirements for clarification."""
    
    def _build_clarification_prompt(self, req_set: RequirementSet, questions: list[str]) -> str:
        """Build clarification prompt."""
        return f"""Clarify the following architectural requirements based on user answers.

Current requirements: {req_set}

Questions asked:
{chr(10).join(f"- {q}" for q in questions)}

User responses: [To be filled by interactive session]

Return updated requirement set with clarifications applied."""
    
    def _get_extraction_schema(self) -> dict:
        """Get JSON schema for structured extraction output."""
        return {
            "type": "object",
            "properties": {
                "plot": {"type": "object"},
                "building": {"type": "object"},
                "floors": {"type": "array", "items": {"type": "object"}},
                "rooms": {"type": "array", "items": {"type": "object"}},
                "dimensions": {"type": "array", "items": {"type": "object"}},
                "orientations": {"type": "array", "items": {"type": "object"}},
                "access": {"type": "array", "items": {"type": "object"}},
                "circulation": {"type": "array", "items": {"type": "object"}},
                "budget": {"type": "object"},
                "style": {"type": "object"},
                "jurisdiction": {"type": "object"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "warnings": {"type": "array", "items": {"type": "string"}},
                "raw": {"type": "string"},
            },
            "required": ["confidence", "raw"],
        }
    
    def _parse_response(self, response: dict) -> RequirementSet:
        """Parse AI response into RequirementSet."""
        req_set = RequirementSet()
        
        # Parse plot
        if response.get("plot"):
            req_set.plot = PlotRequirementParams(**response["plot"])
        
        # Parse building
        if response.get("building"):
            req_set.building = BuildingRequirementParams(**response["building"])
        
        # Parse floors
        for floor_data in response.get("floors", []):
            req_set.floors.append(FloorRequirementParams(**floor_data))
        
        # Parse rooms
        for room_data in response.get("rooms", []):
            req_set.rooms.append(RoomRequirementParams(**room_data))
        
        # Parse dimensions
        for dim_data in response.get("dimensions", []):
            req_set.dimensions.append(DimensionRequirementParams(**dim_data))
        
        # Parse orientations
        for orient_data in response.get("orientations", []):
            req_set.orientations.append(OrientationRequirementParams(**orient_data))
        
        # Parse access
        for access_data in response.get("access", []):
            req_set.access.append(AccessRequirementParams(**access_data))
        
        # Parse circulation
        for circ_data in response.get("circulation", []):
            req_set.circulation.append(CirculationRequirementParams(**circ_data))
        
        # Parse budget
        if response.get("budget"):
            req_set.budget = BudgetRequirementParams(**response["budget"])
        
        # Parse style
        if response.get("style"):
            req_set.style = StyleRequirementParams(**response["style"])
        
        # Parse jurisdiction
        if response.get("jurisdiction"):
            req_set.jurisdiction = JurisdictionRequirementParams(**response["jurisdiction"])
        
        return req_set
    
    def _apply_clarifications(self, req_set: RequirementSet, clarifications: dict) -> RequirementSet:
        """Apply clarifications to requirement set."""
        # Simplified - would merge clarifications into req_set
        return req_set


class MockRequirementExtractor(RequirementExtractor):
    """Mock extractor for testing/offline use."""
    
    def __init__(self):
        self.factory = RequirementFactory()
    
    def extract(self, natural_language: str, context: dict | None = None) -> ExtractionResult:
        """Mock extraction - returns basic requirements."""
        project_id = context.get("project_id", "test") if context else "test"
        
        # Create a basic requirement set based on keywords
        req_set = RequirementSet()
        
        # Simple keyword-based extraction
        text_lower = natural_language.lower()
        
        # Plot
        if "plot" in text_lower or "site" in text_lower or "land" in text_lower:
            req_set.plot = PlotRequirementParams(
                min_area_mm2=100_000_000,  # 100m²
                max_area_mm2=500_000_000,   # 500m²
            )
        
        # Building
        if "house" in text_lower or "building" in text_lower or "home" in text_lower:
            # Check for explicit floor mentions (not just any number)
            import re
            floor_patterns = [
                r'\b(?:single[-\s]?story|one[-\s]?story|ground[-\s]?floor)\b',
                r'\b(?:two[-\s]?story|second[-\s]?story|first[-\s]?floor)\b',
                r'\b(?:three[-\s]?story|third[-\s]?story|second[-\s]?floor)\b',
                r'\b(?:(\d+)[-\s]?(?:story|storey|floor)s?)\b',
            ]
            floors = 1
            for pattern in floor_patterns:
                match = re.search(pattern, text_lower)
                if match:
                    if pattern == floor_patterns[3]:
                        floors = int(match.group(1))
                    elif 'single' in match.group(0) or 'one' in match.group(0) or 'ground' in match.group(0):
                        floors = 1
                    elif 'two' in match.group(0) or 'second' in match.group(0) or 'first' in match.group(0):
                        floors = 2
                    elif 'three' in match.group(0) or 'third' in match.group(0):
                        floors = 3
                    break
            req_set.building = BuildingRequirementParams(
                min_floors=floors,
                max_floors=floors,
                building_type="residential",
            )
            req_set.floors.append(FloorRequirementParams(level=0))
            if floors > 1:
                req_set.floors.append(FloorRequirementParams(level=1))
        
        # Rooms
        # Check for number words and digits
        import re
        has_three = "three" in text_lower or re.search(r'\b3\b', text_lower)
        has_two = "two" in text_lower or re.search(r'\b2\b', text_lower)
        
        room_types = {
            "bedroom": 3 if has_three else (2 if has_two else 1),
            "bathroom": 2 if has_two else 1,
            "kitchen": 1,
            "living": 1,
        }
        
        for room_type, count in room_types.items():
            if room_type in text_lower or count > 0:
                for i in range(count):
                    # Room geometry is 4000x4000 in precision units (2m x 2m = 4m² = 4,000,000 mm²)
                    # Set min_area to match the actual room size
                    base_area = 4_000_000  # 4m² in mm²
                    if room_type == "bedroom":
                        min_area = 4_000_000  # 4m² minimum for bedroom
                    elif room_type == "living":
                        min_area = 4_000_000  # 4m² minimum for living
                    else:
                        min_area = 3_000_000  # 3m² for bathroom/kitchen
                    req_set.rooms.append(RoomRequirementParams(
                        room_type=room_type,
                        min_area_mm2=min_area,
                    ))
        
        # Jurisdiction - default to Nepal if mentioned
        if "nepal" in text_lower or "kathmandu" in text_lower:
            req_set.jurisdiction = JurisdictionRequirementParams(
                jurisdiction_code="NP-KTM",
                regulation_set="national_building_code",
            )
        
        # Dimensions - add standard room dimensions
        req_set.dimensions.append(DimensionRequirementParams(
            target_mm=3000, tolerance_mm=50, dimension_type="minimum", applies_to="room"
        ))
        req_set.dimensions.append(DimensionRequirementParams(
            target_mm=2400, tolerance_mm=50, dimension_type="minimum", applies_to="ceiling_height"
        ))
        req_set.dimensions.append(DimensionRequirementParams(
            target_mm=5000, tolerance_mm=100, dimension_type="minimum", applies_to="plot_frontage"
        ))
        req_set.dimensions.append(DimensionRequirementParams(
            target_mm=10000, tolerance_mm=100, dimension_type="minimum", applies_to="plot_depth"
        ))
        
        entities = req_set.to_entities(project_id)
        
        return ExtractionResult(
            requirement_set=req_set,
            entities=entities,
            confidence=0.7,
            raw_response=f"Mock extraction for: {natural_language}",
            warnings=["Using mock extractor - results are approximate"],
        )
    
    def clarify(self, requirement_set: RequirementSet, questions: list[str]) -> RequirementSet:
        """Mock clarification - returns unchanged."""
        return requirement_set


def create_extractor(provider: AIProvider | None = None) -> RequirementExtractor:
    """Factory to create appropriate extractor."""
    if provider is None:
        return MockRequirementExtractor()
    return AIRequirementExtractor(provider)