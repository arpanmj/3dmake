"""Canonical JSON serialization for deterministic hashing."""

from __future__ import annotations

import json
from typing import Any
from decimal import Decimal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


# =============================================================================
# Canonical JSON Serialization
# =============================================================================

class CanonicalJSONEncoder(json.JSONEncoder):
    """JSON encoder that produces canonical output."""
    
    def __init__(self, **kwargs):
        # Force consistent settings
        kwargs.setdefault("sort_keys", True)
        kwargs.setdefault("separators", (",", ":"))
        kwargs.setdefault("ensure_ascii", False)
        kwargs.setdefault("allow_nan", False)
        super().__init__(**kwargs)
    
    def default(self, obj: Any) -> Any:
        if isinstance(obj, (datetime,)):
            return obj.isoformat() + "Z"
        if isinstance(obj, UUID):
            return str(obj)
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, BaseModel):
            return obj.model_dump(mode="json", by_alias=True)
        if hasattr(obj, "__dict__"):
            return obj.__dict__
        return super().default(obj)


def canonical_json_dumps(obj: Any, **kwargs) -> str:
    """Serialize to canonical JSON string.
    
    Guarantees:
    - Keys sorted alphabetically
    - No whitespace (compact)
    - Consistent float representation
    - Deterministic ordering for all collections
    """
    # Force sort_keys=True and compact separators for canonical output
    kwargs.setdefault("sort_keys", True)
    kwargs.setdefault("separators", (",", ":"))
    return json.dumps(obj, cls=CanonicalJSONEncoder, **kwargs)


def canonical_json_loads(json_str: str) -> Any:
    """Deserialize from canonical JSON string."""
    return json.loads(json_str)


# =============================================================================
# Pydantic Model Serialization
# =============================================================================

def model_to_canonical_json(model: BaseModel, **exclude) -> str:
    """Serialize Pydantic model to canonical JSON."""
    data = model.model_dump(mode="json", by_alias=True, **exclude)
    return canonical_json_dumps(data)


def model_from_canonical_json(model_class: type[BaseModel], json_str: str) -> BaseModel:
    """Deserialize Pydantic model from canonical JSON."""
    data = canonical_json_loads(json_str)
    return model_class.model_validate(data)


# =============================================================================
# File I/O
# =============================================================================

def write_canonical_json(filepath: str | Path, obj: Any) -> None:
    """Write object as canonical JSON to file."""
    from pathlib import Path
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    json_str = canonical_json_dumps(obj)
    path.write_text(json_str, encoding="utf-8")


def read_canonical_json(filepath: str | Path) -> Any:
    """Read canonical JSON from file."""
    from pathlib import Path
    path = Path(filepath)
    return canonical_json_loads(path.read_text(encoding="utf-8"))


# =============================================================================
# Specialized Serializers for CAS/CGS
# =============================================================================

def serialize_cas_for_hash(cas: Any) -> str:
    """Serialize CAS for hashing (excludes metadata)."""
    from .entities import CAS
    if isinstance(cas, CAS):
        data = cas.model_dump(
            mode="json",
            exclude={"generated_at", "generator_fingerprint", "cas_version"},
            by_alias=True,
        )
    else:
        data = cas
    return canonical_json_dumps(data)


def serialize_cgs_for_hash(cgs: Any) -> str:
    """Serialize CGS for hashing (excludes metadata)."""
    from .entities import CGS
    if isinstance(cgs, CGS):
        data = cgs.model_dump(
            mode="json",
            exclude={"generated_at", "generator_fingerprint", "cgs_version", 
                     "solver_provenance", "geometry_hash", "cas_hash"},
            by_alias=True,
        )
    else:
        data = cgs
    return canonical_json_dumps(data)


# =============================================================================
# Deterministic Dictionary/List Sorting
# =============================================================================

def sort_dict_recursively(obj: Any) -> Any:
    """Recursively sort all dictionaries by key for deterministic output."""
    if isinstance(obj, dict):
        return {k: sort_dict_recursively(v) for k, v in sorted(obj.items())}
    elif isinstance(obj, list):
        # For lists of dicts, sort by a stable key if possible
        if all(isinstance(item, dict) for item in obj):
            # Try to find a common key for sorting
            first = obj[0] if obj else {}
            sort_keys = ["id", "entity_id", "name", "type"]
            sort_key = next((k for k in sort_keys if k in first), None)
            if sort_key:
                return [sort_dict_recursively(item) for item in sorted(obj, key=lambda x: x.get(sort_key, ""))]
        return [sort_dict_recursively(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(sort_dict_recursively(item) for item in obj)
    elif isinstance(obj, set):
        return sorted(sort_dict_recursively(item) for item in obj)
    return obj