"""SHA-256 canonical hashing for CAS, CGS, and artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .entities import CAS, CGS
from .serialization import canonical_json_dumps


# =============================================================================
# Constants
# =============================================================================

HASH_ALGORITHM = "sha256"
HASH_PREFIX = "sha256:"


# =============================================================================
# Core Hashing Functions
# =============================================================================

def compute_hash(data: bytes) -> str:
    """Compute SHA-256 hash of bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_hash_hex(data: str) -> str:
    """Compute SHA-256 hash of string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def compute_file_hash(filepath: Path, chunk_size: int = 8192) -> str:
    """Compute SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    with filepath.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_file_hash(filepath: Path, expected_hash: str) -> bool:
    """Verify file hash matches expected."""
    return compute_file_hash(filepath) == expected_hash


# =============================================================================
# CAS/CGS Hashing
# =============================================================================

def hash_cas(cas: CAS) -> str:
    """Compute canonical hash of CAS.
    
    Uses canonical JSON serialization for deterministic hashing.
    """
    # Serialize CAS to canonical JSON (excludes metadata fields that don't affect geometry)
    cas_data = cas.model_dump(
        mode="json",
        exclude={"generated_at", "generator_fingerprint", "cas_version"},
        by_alias=True,
    )
    json_str = canonical_json_dumps(cas_data)
    return compute_hash_hex(json_str)


def hash_cgs(cgs: CGS) -> str:
    """Compute canonical hash of CGS.
    
    Uses canonical JSON serialization for deterministic hashing.
    """
    cgs_data = cgs.model_dump(
        mode="json",
        exclude={"generated_at", "generator_fingerprint", "cgs_version", "solver_provenance",
                 "geometry_hash", "cas_hash"},
        by_alias=True,
    )
    json_str = canonical_json_dumps(cgs_data)
    return compute_hash_hex(json_str)


def hash_cas_cgs_pair(cas: CAS, cgs: CGS) -> tuple[str, str]:
    """Compute both CAS and CGS hashes, returning (cas_hash, cgs_hash)."""
    cas_hash = hash_cas(cas)
    cgs_hash = hash_cgs(cgs)
    return cas_hash, cgs_hash


# =============================================================================
# Artifact Hashing
# =============================================================================

def hash_artifact(filepath: Path) -> str:
    """Compute hash of an artifact file."""
    return compute_file_hash(filepath)


def hash_artifact_bytes(data: bytes) -> str:
    """Compute hash of artifact bytes."""
    return compute_hash(data)


# =============================================================================
# Manifest Hashing
# =============================================================================

def hash_manifest(manifest: dict[str, Any]) -> str:
    """Compute hash of publication manifest."""
    # Exclude metadata that doesn't affect content
    manifest_data = {k: v for k, v in manifest.items() if k not in {"created_at", "manifest_id"}}
    json_str = canonical_json_dumps(manifest_data)
    return compute_hash_hex(json_str)


# =============================================================================
# Hash Verification
# =============================================================================

def verify_cas_hash(cas: CAS, expected_hash: str) -> bool:
    """Verify CAS hash matches expected."""
    return hash_cas(cas) == expected_hash


def verify_cgs_hash(cgs: CGS, expected_hash: str) -> bool:
    """Verify CGS hash matches expected."""
    return hash_cgs(cgs) == expected_hash


def verify_cas_cgs_consistency(cas: CAS, cgs: CGS, expected_cas_hash: str, expected_cgs_hash: str) -> tuple[bool, list[str]]:
    """Verify CAS/CGS pair matches expected hashes.
    
    Returns (is_consistent, error_messages).
    """
    errors = []
    cas_hash = hash_cas(cas)
    cgs_hash = hash_cgs(cgs)
    
    if cas_hash != expected_cas_hash:
        errors.append(f"CAS hash mismatch: expected {expected_cas_hash}, got {cas_hash}")
    
    if cgs_hash != expected_cgs_hash:
        errors.append(f"CGS hash mismatch: expected {expected_cgs_hash}, got {cgs_hash}")
    
    # Verify CGS references CAS hash
    if cgs.cas_hash and cgs.cas_hash != cas_hash:
        errors.append(f"CGS references different CAS hash: {cgs.cas_hash} != {cas_hash}")
    
    return len(errors) == 0, errors


# =============================================================================
# Dependency Hashing
# =============================================================================

def hash_dependency_set(dependencies: dict[str, str]) -> str:
    """Compute hash of a dependency set (entity_id -> hash)."""
    # Sort by entity_id for determinism
    sorted_deps = sorted(dependencies.items())
    json_str = canonical_json_dumps(dict(sorted_deps))
    return compute_hash_hex(json_str)


# =============================================================================
# Generator Fingerprinting
# =============================================================================

def compute_generator_fingerprint(component: str, version: str, config_hash: str = "") -> str:
    """Compute fingerprint for a generator component.
    
    Used to track which code version generated CAS/CGS.
    """
    data = f"{component}:{version}:{config_hash}"
    return compute_hash_hex(data)[:16]  # Short fingerprint


# =============================================================================
# Staleness Detection
# =============================================================================

def detect_stale_cas(cas: CAS, stored_cas_hash: str) -> bool:
    """Check if CAS has been modified since stored hash."""
    return hash_cas(cas) != stored_cas_hash


def detect_stale_cgs(cgs: CGS, stored_cgs_hash: str) -> bool:
    """Check if CGS has been modified since stored hash."""
    return hash_cgs(cgs) != stored_cgs_hash


def detect_stale_artifact(filepath: Path, stored_hash: str) -> bool:
    """Check if artifact file has been modified since stored hash."""
    if not filepath.exists():
        return True
    return compute_file_hash(filepath) != stored_hash