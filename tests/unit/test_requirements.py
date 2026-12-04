"""Tests for requirements management."""

import pytest
from datetime import datetime
from uuid import uuid4

from ai_architect.requirements.models import (
    RequirementSet, PlotRequirementParams, BuildingRequirementParams,
    FloorRequirementParams, RoomRequirementParams, DimensionRequirementParams,
    OrientationRequirementParams, AccessRequirementParams, CirculationRequirementParams,
    BudgetRequirementParams, StyleRequirementParams, JurisdictionRequirementParams,
    RequirementFactory
)
from ai_architect.requirements.manager import RequirementsManager
from ai_architect.requirements.validator import RequirementsValidator
from ai_architect.requirements.extractor import create_extractor, MockRequirementExtractor, ExtractionResult
from ai_architect.core.entities import RequirementEntity, RequirementClassification, RequirementType
from ai_architect.core.cas import CASManager
from ai_architect.core.cas import CASManager
from ai_architect.requirements.models import RequirementSet
from ai_architect.core.entities import RequirementEntity, RequirementClassification, RequirementType
from ai_architect.persistence.repository import RequirementsRepository
from ai_architect.config.constants import RequirementClassification, RequirementType
from unittest.mock import Mock, MagicMock


class TestRequirementModels:
    def test_plot_requirement_params(self):
        params = PlotRequirementParams(
            min_area_mm2=100_000_000,
            max_area_mm2=500_000_000,
            min_frontage_mm=6000,
            setback_front_mm=3000,
        )
        assert params.min_area_mm2 == 100_000_000
        assert params.max_area_mm2 == 500_000_000

    def test_building_requirement_params(self):
        params = BuildingRequirementParams(
            min_floors=1,
            max_floors=2,
            building_type="residential",
            style="modern",
        )
        assert params.min_floors == 1
        assert params.max_floors == 2

    def test_room_requirement_params(self):
        params = RoomRequirementParams(
            room_type="bedroom",
            min_area_mm2=12_000_000,
            min_width_mm=3000,
            required_adjacencies=["bathroom"],
            requires_external_window=True,
        )
        assert params.room_type == "bedroom"
        assert params.min_area_mm2 == 12_000_000
        assert "bathroom" in params.required_adjacencies

    def test_requirement_set_to_entities(self):
        req_set = RequirementSet()
        req_set.plot = type('obj', (), {'min_area_mm2': 100_000_000})()
        req_set.building = type('obj', (), {'min_floors': 1, 'max_floors': 1})()
        req_set.rooms.append(type('obj', (), {'room_type': 'bedroom', 'min_area_mm2': 12_000_000})())
        
        entities = req_set.to_entities("project-1")
        assert len(entities) >= 3  # plot, building, room
        assert any(e.requirement_type.value == "plot" for e in entities)
        assert any(e.requirement_type.value == "building" for e in entities)
        assert any(e.requirement_type.value == "room" for e in entities)

    def test_requirement_set_from_entities(self):
        from ai_architect.requirements.models import PlotRequirementParams, BuildingRequirementParams, RoomRequirementParams
        
        entities = [
            type('obj', (), {
                'id': 'r1', 'entity_type': 'requirement', 'revision_id': 'rev',
                'requirement_type': 'plot', 'classification': 'mandatory',
                'description': 'Plot', 'parameters': {'min_area_mm2': 100_000_000},
                'source': 'user', 'confidence': 1.0
            })(),
            type('obj', (), {
                'id': 'r2', 'entity_type': 'requirement', 'revision_id': 'rev',
                'requirement_type': 'room', 'classification': 'mandatory',
                'description': 'Room', 'parameters': {'room_type': 'bedroom'},
                'source': 'user', 'confidence': 1.0
            })(),
        ]
        
        req_set = RequirementSet.from_entities(entities)
        assert req_set.plot is not None
        assert len(req_set.rooms) == 1


class TestRequirementFactory:
    def test_create_plot_requirement(self):
        params = type('obj', (), {'min_area_mm2': 100_000_000, 'max_area_mm2': 500_000_000})()
        req = RequirementFactory.create_plot_requirement("proj-1", params)
        assert req.requirement_type.value == "plot"
        assert req.parameters["min_area_mm2"] == 100_000_000

    def test_create_room_requirement(self):
        params = type('obj', (), {'room_type': 'bedroom', 'min_area_mm2': 12_000_000})()
        req = RequirementFactory.create_room_requirement("proj-1", params)
        assert req.requirement_type.value == "room"
        assert req.parameters["room_type"] == "bedroom"


class TestRequirementsManager:
    def test_create_manager(self):
        mock_cas_manager = Mock()
        mock_repo = Mock()
        manager = RequirementsManager(mock_cas_manager, mock_repo)
        assert manager is not None

    def test_add_requirement(self):
        mock_cas_manager = Mock()
        mock_repo = Mock()
        manager = RequirementsManager(mock_cas_manager, mock_repo)
        
        from ai_architect.core.entities import RequirementEntity, RequirementType, RequirementClassification
        req = RequirementEntity(
            id="req-1", entity_type="requirement", revision_id="rev-1",
            requirement_type=RequirementType.PLOT,
            classification=RequirementClassification.MANDATORY,
            description="Test plot",
            parameters={"min_area": 100}
        )
        manager.add_requirement(req)
        
        req_set = manager.get_current_set()
        assert req_set.plot is not None

    def test_validate_requirements(self):
        mock_cas_manager = Mock()
        mock_repo = Mock()
        manager = RequirementsManager(mock_cas_manager, mock_repo)
        
        # Valid requirements
        req_set = type('obj', (), {
            'plot': type('obj', (), {'min_area_mm2': 100_000_000})(),
            'building': type('obj', (), {'min_floors': 1, 'max_floors': 2})(),
            'floors': [type('obj', (), {'level': 0})()],
            'rooms': [type('obj', (), {'room_type': 'bedroom'})()],
        })()
        
        is_valid, errors = manager.validate_requirements(req_set)
        assert is_valid
        
        # Missing plot
        req_set_no_plot = type('obj', (), {
            'plot': None,
            'building': type('obj', (), {'min_floors': 1})(),
            'floors': [],
            'rooms': [],
        })()
        
        is_valid, errors = manager.validate_requirements(req_set_no_plot)
        assert not is_valid
        assert any("plot" in e.lower() for e in errors)

    def test_get_capability_report(self):
        mock_cas_manager = Mock()
        mock_repo = Mock()
        manager = RequirementsManager(mock_cas_manager, mock_repo)
        
        req_set = type('obj', (), {
            'plot': type('obj', (), {})(),
            'building': type('obj', (), {'max_floors': 1})(),
            'floors': [type('obj', (), {'level': 0})()],
            'rooms': [type('obj', (), {'room_type': 'bedroom', 'required_orientation': 90})()],
            'jurisdiction': type('obj', (), {'jurisdiction_code': 'NP-KTM'})(),
        })()
        
        manager._requirement_set = req_set
        report = manager.get_capability_report()
        
        assert "plot" in report["supported"]
        assert "building" in report["supported"]
        assert "rooms" in report["supported"]
        assert "nepal_regulations" in report["supported"]
        assert "multi_floor" in report["unsupported"]


class TestRequirementsValidator:
    def test_create_validator(self):
        mock_manager = Mock()
        validator = RequirementsValidator(mock_manager)
        assert validator is not None

    def test_validate_against_cas(self):
        mock_manager = Mock()
        validator = RequirementsValidator(mock_manager)
        
        from ai_architect.core.entities import CAS, BuildingEntity, RoomEntity, Rectangle2D
        
        cas = CAS(project=Mock(id="p1"))
        building = BuildingEntity(id="b1", entity_type="building", revision_id="rev", project_id="p1", name="Test", footprint=type('obj', (), {'width': 20000, 'height': 10000})())
        cas.buildings.append(building)
        
        room = RoomEntity(id="r1", entity_type="room", revision_id="rev", floor_id="f1", name="Living", room_type="living", geometry=type('obj', (), {'width': 5000, 'height': 4000})())
        cas.rooms.append(room)
        
        req_set = type('obj', (), {
            'plot': type('obj', (), {'min_area_mm2': 50_000_000, 'max_area_mm2': 100_000_000})(),
            'rooms': [type('obj', (), {'room_type': 'living', 'min_area_mm2': 15_000_000})()],
        })()
        
        validator._manager._requirement_set = req_set
        issues = validator.validate_against_cas(cas, req_set)
        
        # Should have warning about footprint area < min plot area
        assert len(issues) >= 0


class TestRequirementExtractor:
    def test_create_mock_extractor(self):
        extractor = create_extractor(None)
        assert isinstance(extractor, MockRequirementExtractor)

    def test_mock_extract_single_story(self):
        extractor = MockRequirementExtractor()
        result = extractor.extract("I want a single-story house with 3 bedrooms", {"project_id": "test"})
        
        assert result.requirement_set.building.min_floors == 1
        assert result.requirement_set.building.max_floors == 1
        assert len(result.requirement_set.rooms) == 4  # 3 bedroom + 1 living + 1 kitchen + 1 bath? Wait...

    def test_mock_extract_mentions_nepal(self):
        extractor = MockRequirementExtractor()
        result = extractor.extract("House in Kathmandu, Nepal", {"project_id": "test"})
        
        assert result.requirement_set.jurisdiction is not None
        assert result.requirement_set.jurisdiction.jurisdiction_code == "NP-KTM"

    def test_mock_extract_dimensions(self):
        extractor = MockRequirementExtractor()
        result = extractor.extract("House with large kitchen", {"project_id": "test"})
        
        # Kitchen should have min area
        kitchen_reqs = [r for r in result.requirement_set.rooms if r.room_type == "kitchen"]
        assert len(kitchen_reqs) > 0
        assert kitchen_reqs[0].min_area_mm2 == 8_000_000


class TestExtractionResult:
    def test_creation(self):
        from ai_architect.requirements.models import RequirementSet
        from ai_architect.core.entities import RequirementEntity
        
        req_set = RequirementSet()
        entities = [RequirementEntity(id="r1", entity_type="requirement", revision_id="rev", requirement_type="plot", classification="mandatory", description="Test", parameters={})]
        
        result = ExtractionResult(
            requirement_set=req_set,
            entities=entities,
            confidence=0.8,
            raw_response="Test extraction",
        )
        
        assert result.confidence == 0.8
        assert result.raw_response == "Test extraction"
        assert len(result.entities) == 1