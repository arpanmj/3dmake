"""Tests for canonical JSON serialization."""

import json
import pytest
from datetime import datetime
from uuid import uuid4
from decimal import Decimal

from ai_architect.core.serialization import (
    canonical_json_dumps, canonical_json_loads,
    model_to_canonical_json, model_from_canonical_json,
    write_canonical_json, read_canonical_json,
    serialize_cas_for_hash, serialize_cgs_for_hash,
    sort_dict_recursively
)
from ai_architect.core.entities import ProjectEntity, Rectangle2D, Point2D
from ai_architect.core.entities import EntityType
from ai_architect.config.constants import PRECISION_UNIT_MM


class TestCanonicalJSONDumps:
    def test_sorts_keys(self):
        data = {"b": 1, "a": 2, "c": 3}
        result = canonical_json_dumps(data)
        assert result == '{"a":2,"b":1,"c":3}'

    def test_compact_output(self):
        data = {"a": 1}
        result = canonical_json_dumps(data)
        assert " " not in result
        assert "\n" not in result

    def test_handles_datetime(self):
        dt = datetime(2024, 1, 15, 12, 30, 45, tzinfo=timezone.utc)
        data = {"date": dt}
        result = canonical_json_dumps(data)
        assert "2024-01-15T12:30:45Z" in result

    def test_handles_uuid(self):
        uid = uuid4()
        data = {"id": uid}
        result = canonical_json_dumps(data)
        assert str(uid) in result

    def test_handles_decimal(self):
        data = {"price": Decimal("19.99")}
        result = canonical_json_dumps(data)
        assert "19.99" in result

    def test_handles_nested_dict(self):
        data = {"outer": {"inner_b": 2, "inner_a": 1}}
        result = canonical_json_dumps(data)
        # Keys should be sorted at all levels
        assert result == '{"outer":{"inner_a":1,"inner_b":2}}'

    def test_handles_list_of_dicts(self):
        data = {"items": [{"id": "b", "val": 2}, {"id": "a", "val": 1}]}
        result = canonical_json_dumps(data)
        # Should sort by "id" key
        assert '"id":"a"' in result
        assert '"id":"b"' in result


class TestCanonicalJSONLoads:
    def test_loads_basic(self):
        json_str = '{"a":1,"b":2}'
        result = canonical_json_loads(json_str)
        assert result == {"a": 1, "b": 2}


class TestModelSerialization:
    def test_model_to_canonical_json(self):
        project = ProjectEntity(
            id="test-id",
            entity_type=EntityType.PROJECT,
            revision_id="rev-1",
            name="Test Project",
        )
        result = model_to_canonical_json(project)
        assert '"name":"Test Project"' in result
        assert '"id":"test-id"' in result

    def test_model_from_canonical_json(self):
        json_str = '{"id":"test-id","entity_type":"project","revision_id":"rev-1","name":"Test Project"}'
        project = model_from_canonical_json(ProjectEntity, json_str)
        assert project.id == "test-id"
        assert project.name == "Test Project"

    def test_exclude_fields(self):
        project = ProjectEntity(
            id="test-id", entity_type=EntityType.PROJECT, revision_id="rev-1", name="Test"
        )
        # Exclude updated_at field
        result = model_to_canonical_json(project, exclude={"updated_at"})
        assert "updated_at" not in result


class TestFileIO:
    def test_write_read_canonical_json(self, tmp_path):
        data = {"key": "value", "number": 42}
        filepath = tmp_path / "test.json"
        write_canonical_json(filepath, data)
        loaded = read_canonical_json(filepath)
        assert loaded == data


class TestSortDictRecursively:
    def test_sorts_nested_dicts(self):
        data = {"b": {"d": 1, "c": 2}, "a": 3}
        result = sort_dict_recursively(data)
        assert list(result.keys()) == ["a", "b"]
        assert list(result["b"].keys()) == ["c", "d"]

    def test_sorts_list_of_dicts_by_id(self):
        data = [{"id": "b", "val": 2}, {"id": "a", "val": 1}]
        result = sort_dict_recursively(data)
        assert result[0]["id"] == "a"
        assert result[1]["id"] == "b"

    def test_sorts_list_of_dicts_by_name(self):
        data = [{"name": "zebra"}, {"name": "apple"}]
        result = sort_dict_recursively(data)
        assert result[0]["name"] == "apple"
        assert result[1]["name"] == "zebra"

    def test_handles_sets(self):
        data = {3, 1, 2}
        result = sort_dict_recursively(data)
        assert result == [1, 2, 3]

    def test_handles_tuples(self):
        data = (3, 1, 2)
        result = sort_dict_recursively(data)
        assert result == (1, 2, 3)


# Missing import
from datetime import timezone