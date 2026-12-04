"""Tests for SHA-256 canonical hashing."""

import hashlib
import pytest
from pathlib import Path
from uuid import uuid4

from ai_architect.core.hashing import (
    compute_hash, compute_hash_hex, compute_file_hash, verify_file_hash,
    hash_cas, hash_cgs, hash_cas_cgs_pair,
    verify_cas_hash, verify_cgs_hash, verify_cas_cgs_consistency,
    hash_dependency_set, compute_generator_fingerprint,
    detect_stale_cas, detect_stale_cgs, detect_stale_artifact,
    hash_artifact, hash_artifact_bytes, hash_manifest
)
from ai_architect.core.entities import CAS, CGS, ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, Rectangle2D, Point2D
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.core.entities import ProjectEntity, BuildingEntity, FloorEntity, RoomEntity, EntityType, Rectangle2D, Point2D
from ai_architect.config.constants import PRECISION_UNIT_MM
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager


class TestBasicHashing:
    def test_compute_hash_bytes(self):
        data = b"test data"
        result = compute_hash(data)
        expected = hashlib.sha256(data).hexdigest()
        assert result == expected

    def test_compute_hash_string(self):
        data = "test string"
        result = compute_hash_hex(data)
        expected = hashlib.sha256(data.encode("utf-8")).hexdigest()
        assert result == expected

    def test_compute_file_hash(self, tmp_path):
        file_path = tmp_path / "test.txt"
        file_path.write_text("test content")
        result = compute_file_hash(file_path)
        expected = hashlib.sha256(b"test content").hexdigest()
        assert result == expected

    def test_verify_file_hash(self, tmp_path):
        file_path = tmp_path / "test.txt"
        file_path.write_text("test content")
        hash_val = compute_file_hash(file_path)
        assert verify_file_hash(file_path, hash_val)
        assert not verify_file_hash(file_path, "wrong_hash")


class TestCASHashing:
    def test_hash_cas(self):
        project = ProjectEntity(
            id="p1", entity_type="project", revision_id="rev-1", name="Test"
        )
        cas = CAS(project=project)
        cas_hash = hash_cas(cas)
        assert len(cas_hash) == 64  # SHA-256 hex
        assert all(c in "0123456789abcdef" for c in cas_hash)

    def test_cas_hash_deterministic(self):
        project = ProjectEntity(
            id="p1", entity_type="project", revision_id="rev-1", name="Test"
        )
        cas1 = CAS(project=project)
        cas2 = CAS(project=project)
        assert hash_cas(cas1) == hash_cas(cas2)

    def test_cas_hash_changes_with_content(self):
        project1 = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test1")
        project2 = ProjectEntity(id="p2", entity_type="project", revision_id="rev-1", name="Test2")
        cas1 = CAS(project=project1)
        cas2 = CAS(project=project2)
        assert hash_cas(cas1) != hash_cas(cas2)

    def test_verify_cas_hash(self):
        project = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test")
        cas = CAS(project=project)
        cas_hash = hash_cas(cas)
        assert verify_cas_hash(cas, cas_hash)
        assert not verify_cas_hash(cas, "wrong_hash")


class TestCGSHashing:
    def test_hash_cgs(self):
        cgs = CGS()
        cgs_hash = hash_cgs(cgs)
        assert len(cgs_hash) == 64

    def test_cgs_hash_deterministic(self):
        cgs1 = CGS()
        cgs2 = CGS()
        assert hash_cgs(cgs1) == hash_cgs(cgs2)


class TestCASCGSHashPair:
    def test_hash_cas_cgs_pair(self):
        from ai_architect.core.cas import CASManager
        from ai_architect.core.cgs import CGSManager
        cas_manager = CASManager()
        cgs_manager = CGSManager()
        
        project = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test")
        cas = CAS(project=project)
        cgs = CGS()
        
        cas_hash, cgs_hash = hash_cas_cgs_pair(cas, cgs)
        assert len(cas_hash) == 64
        assert len(cgs_hash) == 64


class TestVerifyCASCGConsistency:
    def test_consistent_pair(self):
        from ai_architect.core.cas import CASManager
        from ai_architect.core.cgs import CGSManager
        cas_manager = CASManager()
        cgs_manager = CGSManager()
        
        project = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test")
        cas = CAS(project=project)
        cgs = CGS()
        cgs.cas_hash = hash_cas(cas)
        
        is_consistent, errors = verify_cas_cgs_consistency(cas, cgs, hash_cas(cas), hash_cgs(cgs))
        assert is_consistent
        assert len(errors) == 0

    def test_inconsistent_cas(self):
        from ai_architect.core.cas import CASManager
        from ai_architect.core.cgs import CGSManager
        cas_manager = CASManager()
        cgs_manager = CGSManager()
        
        project = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test")
        cas = CAS(project=project)
        cgs = CGS()
        cgs.cas_hash = "wrong_hash"
        
        is_consistent, errors = verify_cas_cgs_consistency(cas, cgs, hash_cas(cas), hash_cgs(cgs))
        assert not is_consistent
        assert len(errors) > 0


class TestDependencyHashing:
    def test_hash_dependency_set(self):
        deps = {"entity1": "hash1", "entity2": "hash2", "entity3": "hash3"}
        result = hash_dependency_set(deps)
        assert len(result) == 64

    def test_dependency_set_order_independent(self):
        deps1 = {"a": "1", "b": "2"}
        deps2 = {"b": "2", "a": "1"}
        assert hash_dependency_set(deps1) == hash_dependency_set(deps2)


class TestGeneratorFingerprint:
    def test_compute_generator_fingerprint(self):
        fp = compute_generator_fingerprint("solver", "1.0.0", "config_hash")
        assert len(fp) == 16
        assert fp == compute_generator_fingerprint("solver", "1.0.0", "config_hash")

    def test_fingerprint_changes_with_version(self):
        fp1 = compute_generator_fingerprint("solver", "1.0.0", "")
        fp2 = compute_generator_fingerprint("solver", "2.0.0", "")
        assert fp1 != fp2


class TestStalenessDetection:
    def test_detect_stale_cas(self):
        project = ProjectEntity(id="p1", entity_type="project", revision_id="rev-1", name="Test")
        cas = CAS(project=project)
        cas_hash = hash_cas(cas)
        
        # Not stale
        assert not detect_stale_cas(cas, cas_hash)
        
        # Modify CAS - should be stale
        from copy import deepcopy
        cas2 = deepcopy(cas)
        cas2.project.name = "Modified"
        assert detect_stale_cas(cas2, cas_hash)

    def test_detect_stale_cgs(self):
        cgs = CGS()
        cgs_hash = hash_cgs(cgs)
        
        assert not detect_stale_cgs(cgs, cgs_hash)
        
        from copy import deepcopy
        cgs2 = deepcopy(cgs)
        cgs2.geometry_hash = "modified"
        assert detect_stale_cgs(cgs2, cgs_hash)

    def test_detect_stale_artifact(self, tmp_path):
        file_path = tmp_path / "artifact.txt"
        file_path.write_text("content")
        hash_val = compute_file_hash(file_path)
        
        assert not detect_stale_artifact(file_path, hash_val)
        
        # Modify file
        file_path.write_text("modified")
        assert detect_stale_artifact(file_path, hash_val)
        
        # Missing file
        file_path.unlink()
        assert detect_stale_artifact(file_path, hash_val)


class TestArtifactHashing:
    def test_hash_artifact(self, tmp_path):
        file_path = tmp_path / "artifact.txt"
        file_path.write_text("artifact content")
        result = hash_artifact(file_path)
        assert len(result) == 64

    def test_hash_artifact_bytes(self):
        data = b"artifact data"
        result = hash_artifact_bytes(data)
        assert result == hashlib.sha256(data).hexdigest()


class TestManifestHashing:
    def test_hash_manifest(self):
        manifest = {
            "manifest_id": "m1",
            "revision_id": "r1",
            "artifacts": [{"artifact_id": "a1", "sha256": "abc"}],
            "created_at": "2024-01-01T00:00:00Z",
        }
        result = hash_manifest(manifest)
        assert len(result) == 64

    def test_manifest_hash_excludes_metadata(self):
        manifest1 = {
            "manifest_id": "m1",
            "revision_id": "r1",
            "artifacts": [],
            "created_at": "2024-01-01T00:00:00Z",
        }
        manifest2 = {
            "manifest_id": "m2",  # Different ID
            "revision_id": "r1",
            "artifacts": [],
            "created_at": "2024-01-02T00:00:00Z",  # Different time
        }
        # Should be same since we exclude manifest_id and created_at
        assert hash_manifest(manifest1) == hash_manifest(manifest2)


# Need to import hashlib for the test
import hashlib