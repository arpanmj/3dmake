"""Core package for AI Architect - CAS, CGS, entities, geometry, hashing, serialization."""

from .entities import CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity
from .cas import CASManager
from .cgs import CGSManager, GeometryReconstructor
from .geometry import (rectangle2d_to_shapely, polygon2d_to_shapely, shapely_to_polygon2d,
                       validate_polygon, validate_rectangle, generate_wall_polygon,
                       build_circulation_graph, check_reachability, find_disconnected_rooms)
from .hashing import hash_cas, hash_cgs, verify_cas_hash, verify_cgs_hash
from .serialization import canonical_json_dumps, canonical_json_loads, model_to_canonical_json
from .validation import ValidationEngine, ValidationRule, ValidationResult, create_default_engine

__all__ = [
    "CAS", "CGS", "ProjectEntity", "BuildingEntity", "FloorEntity", "RoomEntity",
    "CASManager", "CGSManager", "GeometryReconstructor",
    "rectangle2d_to_shapely", "polygon2d_to_shapely", "shapely_to_polygon2d",
    "validate_polygon", "validate_rectangle", "generate_wall_polygon",
    "build_circulation_graph", "check_reachability", "find_disconnected_rooms",
    "hash_cas", "hash_cgs", "verify_cas_hash", "verify_cgs_hash",
    "canonical_json_dumps", "canonical_json_loads", "model_to_canonical_json",
    "ValidationEngine", "ValidationRule", "ValidationResult", "create_default_engine",
]