"""Publication manifest management."""

from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from .database import DatabaseManager
from .repository import ManifestRepository, ArtifactRepository
from ..core.hashing import hash_artifact, hash_manifest as compute_manifest_hash
from ..config.constants import ArtifactType, HASH_ALGORITHM


@dataclass
class ManifestArtifact:
    """Single artifact in a manifest."""
    artifact_id: str
    artifact_type: str
    file_path: str
    sha256: str
    size_bytes: int
    revision_id: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PublicationManifest:
    """Complete publication manifest."""
    manifest_id: str
    revision_id: str
    artifacts: list[ManifestArtifact] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    generator_version: str = "1.0.0"
    generator_fingerprint: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "revision_id": self.revision_id,
            "artifacts": [
                {
                    "artifact_id": a.artifact_id,
                    "artifact_type": a.artifact_type,
                    "file_path": a.file_path,
                    "sha256": a.sha256,
                    "size_bytes": a.size_bytes,
                    "revision_id": a.revision_id,
                    "metadata": a.metadata,
                }
                for a in self.artifacts
            ],
            "created_at": self.created_at,
            "generator_version": self.generator_version,
            "generator_fingerprint": self.generator_fingerprint,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PublicationManifest":
        artifacts = [
            ManifestArtifact(
                artifact_id=a["artifact_id"],
                artifact_type=a["artifact_type"],
                file_path=a["file_path"],
                sha256=a["sha256"],
                size_bytes=a["size_bytes"],
                revision_id=a["revision_id"],
                metadata=a.get("metadata", {}),
            )
            for a in data.get("artifacts", [])
        ]
        return cls(
            manifest_id=data["manifest_id"],
            revision_id=data["revision_id"],
            artifacts=artifacts,
            created_at=data.get("created_at", datetime.utcnow().isoformat() + "Z"),
            generator_version=data.get("generator_version", "1.0.0"),
            generator_fingerprint=data.get("generator_fingerprint", ""),
        )


class ManifestManager:
    """Manages publication manifests and artifact lifecycle."""
    
    def __init__(self, db_manager: DatabaseManager, project_paths: Any):
        self.db = db_manager
        self.paths = project_paths
        self.manifest_repo = ManifestRepository(db_manager)
        self.artifact_repo = ArtifactRepository(db_manager)
    
    def create_manifest(self, revision_id: str, artifacts: list[ManifestArtifact]) -> PublicationManifest:
        """Create a new manifest."""
        manifest = PublicationManifest(
            manifest_id=str(uuid4()),
            revision_id=revision_id,
            artifacts=artifacts,
            generator_fingerprint="manifest_v1",
        )
        return manifest
    
    def compute_manifest_hash(self, manifest: PublicationManifest) -> str:
        """Compute SHA-256 hash of manifest."""
        data = manifest.to_dict()
        # Exclude manifest_id for content hash
        content_data = {k: v for k, v in data.items() if k != "manifest_id"}
        return compute_manifest_hash(content_data)
    
    def save_manifest(self, manifest: PublicationManifest) -> str:
        """Save manifest to database (pending status)."""
        manifest_hash = self.compute_manifest_hash(manifest)
        manifest_id = self.manifest_repo.create(manifest.revision_id, manifest.to_dict(), manifest_hash)
        return manifest_id
    
    def commit_manifest(self, manifest_id: str) -> bool:
        """Commit manifest (atomic transition to committed)."""
        return self.manifest_repo.commit(manifest_id)
    
    def finalize_publication(self, manifest: PublicationManifest, manifest_id: str) -> bool:
        """Finalize publication: commit manifest and update artifact records."""
        manifest_hash = self.compute_manifest_hash(manifest)
        
        with self.db.transaction() as conn:
            # Commit manifest
            cursor = conn.execute(
                "UPDATE manifests SET status = ?, committed_at = ? WHERE id = ? AND status = 'pending'",
                ("committed", datetime.utcnow().isoformat() + "Z", manifest_id)
            )
            if cursor.rowcount == 0:
                return False
            
            # Update artifacts with manifest_id
            for artifact in manifest.artifacts:
                conn.execute(
                    "UPDATE artifacts SET manifest_id = ?, verified_at = ? WHERE id = ?",
                    (manifest_id, datetime.utcnow().isoformat() + "Z", artifact.artifact_id)
                )
        
        return True
    
    def verify_manifest(self, manifest_id: str) -> tuple[bool, list[str]]:
        """Verify all artifacts in manifest exist and hashes match."""
        manifest_data = self.manifest_repo.get(manifest_id)
        if not manifest_data:
            return False, [f"Manifest {manifest_id} not found"]
        
        manifest = PublicationManifest.from_dict(manifest_data["manifest_json"])
        return self.artifact_repo.verify_all(manifest.revision_id)
    
    def get_latest_manifest(self, revision_id: str) -> PublicationManifest | None:
        """Get latest committed manifest for revision."""
        manifests = self.manifest_repo.get_for_revision(revision_id)
        for m in manifests:
            if m.get("status") == "committed":
                return PublicationManifest.from_dict(m["manifest_json"])
        return None


class ArtifactGenerator:
    """Generates and manages artifacts during publication."""
    
    def __init__(self, project_paths: Any):
        self.paths = project_paths
    
    def generate_temp_path(self, artifact_type: str, revision_id: str, filename: str) -> Path:
        """Generate temporary artifact path."""
        return self.paths.temp_artifact_path(artifact_type, f"{revision_id}_{filename}")
    
    def finalize_artifact(self, temp_path: Path, artifact_type: str, 
                          revision_id: str, filename: str) -> tuple[Path, str, int]:
        """Move artifact from temp to final location, compute hash and size."""
        # Compute hash before moving
        sha256 = hash_artifact(temp_path)
        size = temp_path.stat().st_size
        
        # Determine final path
        final_path = self.paths.artifact_path(revision_id, artifact_type, filename)
        final_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Atomic move
        temp_path.replace(final_path)
        
        return final_path, sha256, size
    
    def create_manifest_artifact(self, artifact_id: str, artifact_type: str,
                                 revision_id: str, final_path: Path,
                                 sha256: str, size: int, metadata: dict | None = None) -> ManifestArtifact:
        """Create manifest artifact record."""
        return ManifestArtifact(
            artifact_id=artifact_id,
            artifact_type=artifact_type,
            file_path=str(final_path),
            sha256=sha256,
            size_bytes=size,
            revision_id=revision_id,
            metadata=metadata or {},
        )


# =============================================================================
# Publication Pipeline
# =============================================================================

class PublicationPipeline:
    """Orchestrates the complete publication process."""
    
    def __init__(self, manifest_manager: ManifestManager, artifact_generator: ArtifactGenerator):
        self.manifest_manager = manifest_manager
        self.artifact_generator = artifact_generator
    
    def publish_revision(self, revision_id: str, 
                         artifact_generators: dict[str, callable]) -> tuple[bool, str | None, list[str]]:
        """Execute complete publication pipeline.
        
        Args:
            revision_id: Revision to publish
            artifact_generators: Dict of artifact_type -> generator function
                Generator signature: (revision_id, temp_path) -> (filename, metadata)
        
        Returns:
            (success, manifest_id, errors)
        """
        errors = []
        manifest_artifacts = []
        
        try:
            # Phase 1: Generate all artifacts to temp locations
            for artifact_type, generator in artifact_generators.items():
                try:
                    temp_path = self.artifact_generator.generate_temp_path(
                        artifact_type, revision_id, f"temp_{artifact_type}"
                    )
                    filename, metadata = generator(revision_id, temp_path)
                    
                    # Finalize artifact
                    final_path, sha256, size = self.artifact_generator.finalize_artifact(
                        temp_path, artifact_type, revision_id, filename
                    )
                    
                    # Create manifest artifact record
                    manifest_artifact = self.artifact_generator.create_manifest_artifact(
                        artifact_id=str(uuid4()),
                        artifact_type=artifact_type,
                        revision_id=revision_id,
                        final_path=final_path,
                        sha256=sha256,
                        size=size,
                        metadata=metadata,
                    )
                    manifest_artifacts.append(manifest_artifact)
                    
                except Exception as e:
                    errors.append(f"Failed to generate {artifact_type}: {e}")
            
            if errors:
                return False, None, errors
            
            # Phase 2: Create and save manifest
            manifest = self.manifest_manager.create_manifest(revision_id, manifest_artifacts)
            manifest_id = self.manifest_manager.save_manifest(manifest)
            
            # Phase 3: Finalize publication (atomic)
            success = self.manifest_manager.finalize_publication(manifest, manifest_id)
            
            if not success:
                errors.append("Failed to commit manifest")
                return False, manifest_id, errors
            
            return True, manifest_id, []
            
        except Exception as e:
            errors.append(f"Publication pipeline error: {e}")
            return False, None, errors
    
    def recover_interrupted_publications(self) -> tuple[int, list[str]]:
        """Recover interrupted publications (cleanup temp files, mark failed)."""
        recovered = 0
        errors = []
        
        # Find pending manifests older than threshold
        pending = self.manifest_manager.manifest_repo.find_pending(older_than_hours=1)
        
        for manifest_data in pending:
            try:
                manifest = PublicationManifest.from_dict(manifest_data["manifest_json"])
                
                # Check if artifacts exist
                all_exist = True
                for artifact in manifest.artifacts:
                    if not Path(artifact.file_path).exists():
                        all_exist = False
                        break
                
                if all_exist:
                    # Artifacts exist, commit manifest
                    if self.manifest_manager.commit_manifest(manifest_data["id"]):
                        recovered += 1
                    else:
                        errors.append(f"Failed to commit recovered manifest {manifest_data['id']}")
                else:
                    # Artifacts missing, mark manifest as failed
                    with self.manifest_manager.db.transaction() as conn:
                        conn.execute(
                            "UPDATE manifests SET status = ? WHERE id = ?",
                            ("failed", manifest_data["id"])
                        )
                    errors.append(f"Marked manifest {manifest_data['id']} as failed (missing artifacts)")
                    
            except Exception as e:
                errors.append(f"Recovery error for manifest {manifest_data['id']}: {e}")
        
        # Clean up orphaned temp files
        temp_dir = self.artifact_generator.paths.temp_dir
        if temp_dir.exists():
            for temp_file in temp_dir.rglob("*"):
                if temp_file.is_file():
                    try:
                        temp_file.unlink()
                    except Exception:
                        pass
        
        return recovered, errors