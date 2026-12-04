"""3D asset management."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from pathlib import Path
from datetime import datetime
from uuid import uuid4
from enum import Enum

from ..core.entities import Point2D, Rectangle2D
from ..config.constants import PRECISION_UNIT_MM


class AssetFormat(str, Enum):
    """Supported 3D asset formats."""
    GLTF = "gltf"
    GLB = "glb"
    OBJ = "obj"
    STEP = "step"
    STP = "stp"
    FBX = "fbx"
    COLLADA = "dae"


class AssetStatus(str, Enum):
    """Asset status."""
    IMPORTED = "imported"
    VALIDATED = "validated"
    PLACED = "placed"
    ARCHIVED = "archived"


@dataclass
class AssetMetadata:
    """Metadata for a 3D asset."""
    asset_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    format: AssetFormat = AssetFormat.GLB
    file_path: Path = Path()
    file_hash: str = ""
    file_size: int = 0
    bounding_box: Rectangle2D | None = None  # In mm
    scale: float = 1.0
    units: str = "mm"  # mm, cm, m
    orientation: Point2D | None = None
    materials: list[dict] = field(default_factory=list)
    license: str = ""
    author: str = ""
    source_url: str = ""
    version: str = "1.0"
    tags: list[str] = field(default_factory=list)
    status: AssetStatus = AssetStatus.IMPORTED
    imported_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    validated_at: str | None = None


@dataclass
class AssetInstance:
    """Placed instance of an asset."""
    instance_id: str = field(default_factory=lambda: str(uuid4()))
    asset_id: str = ""
    position: Point2D = field(default_factory=lambda: Point2D(x=0, y=0))
    rotation: float = 0.0  # degrees
    scale: float = 1.0
    host_entity_id: str | None = None  # Room, wall, etc.
    host_type: str = "room"  # room, wall, floor, building
    placed_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    placed_by: str = ""


class AssetManager:
    """Manages 3D asset library and placement."""
    
    def __init__(self, library_dir: Path):
        self.library_dir = Path(library_dir)
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self._assets: dict[str, AssetMetadata] = {}
        self._instances: dict[str, AssetInstance] = {}
        self._load_library()
    
    def _load_library(self) -> None:
        """Load existing assets from library directory."""
        for asset_dir in self.library_dir.iterdir():
            if asset_dir.is_dir():
                meta_file = asset_dir / "metadata.json"
                if meta_file.exists():
                    import json
                    with meta_file.open() as f:
                        data = json.load(f)
                    asset = AssetMetadata(**data)
                    asset.file_path = asset_dir / asset.file_path.name
                    self._assets[asset.asset_id] = asset
    
    def import_asset(self, file_path: Path, name: str | None = None,
                     license: str = "", author: str = "", 
                     source_url: str = "", tags: list[str] | None = None) -> AssetMetadata:
        """Import a new 3D asset."""
        from .validator import validate_asset
        
        # Validate asset
        valid, errors, metadata = validate_asset(file_path)
        if not valid:
            raise ValueError(f"Asset validation failed: {errors}")
        
        # Compute hash
        import hashlib
        hasher = hashlib.sha256()
        with file_path.open("rb") as f:
            while chunk := f.read(8192):
                hasher.update(chunk)
        file_hash = hasher.hexdigest()
        
        # Check for duplicate
        for asset in self._assets.values():
            if asset.file_hash == file_hash:
                raise ValueError(f"Asset already imported: {asset.asset_id}")
        
        # Create asset metadata
        asset = AssetMetadata(
            name=name or file_path.stem,
            format=AssetFormat(file_path.suffix.lower().lstrip(".")),
            file_path=file_path,
            file_hash=file_hash,
            file_size=file_path.stat().st_size,
            bounding_box=metadata.get("bounding_box"),
            scale=metadata.get("scale", 1.0),
            units=metadata.get("units", "mm"),
            materials=metadata.get("materials", []),
            license=license,
            author=author,
            source_url=source_url,
            tags=tags or [],
        )
        
        # Copy to library
        asset_dir = self.library_dir / asset.asset_id
        asset_dir.mkdir(parents=True, exist_ok=True)
        import shutil
        dest_path = asset_dir / file_path.name
        shutil.copy2(file_path, dest_path)
        asset.file_path = dest_path
        
        # Save metadata
        self._save_metadata(asset)
        self._assets[asset.asset_id] = asset
        
        return asset
    
    def _save_metadata(self, asset: AssetMetadata) -> None:
        """Save asset metadata to file."""
        import json
        asset_dir = self.library_dir / asset.asset_id
        asset_dir.mkdir(parents=True, exist_ok=True)
        meta_file = asset_dir / "metadata.json"
        with meta_file.open("w") as f:
            json.dump({
                "asset_id": asset.asset_id,
                "name": asset.name,
                "format": asset.format.value,
                "file_path": str(asset.file_path),
                "file_hash": asset.file_hash,
                "file_size": asset.file_size,
                "bounding_box": asset.bounding_box.__dict__ if asset.bounding_box else None,
                "scale": asset.scale,
                "units": asset.units,
                "orientation": asset.orientation.__dict__ if asset.orientation else None,
                "materials": asset.materials,
                "license": asset.license,
                "author": asset.author,
                "source_url": asset.source_url,
                "version": asset.version,
                "tags": asset.tags,
                "status": asset.status.value,
                "imported_at": asset.imported_at,
                "validated_at": asset.validated_at,
            }, f, indent=2)
    
    def get_asset(self, asset_id: str) -> AssetMetadata | None:
        return self._assets.get(asset_id)
    
    def list_assets(self, tags: list[str] | None = None, 
                    format: AssetFormat | None = None) -> list[AssetMetadata]:
        assets = list(self._assets.values())
        if tags:
            assets = [a for a in assets if any(t in a.tags for t in tags)]
        if format:
            assets = [a for a in assets if a.format == format]
        return assets
    
    def place_asset(self, asset_id: str, position: Point2D, rotation: float = 0.0,
                    scale: float = 1.0, host_entity_id: str | None = None,
                    host_type: str = "room", placed_by: str = "") -> AssetInstance:
        """Place an asset instance in the project."""
        if asset_id not in self._assets:
            raise ValueError(f"Asset {asset_id} not found")
        
        instance = AssetInstance(
            asset_id=asset_id,
            position=position,
            rotation=rotation,
            scale=scale,
            host_entity_id=host_entity_id,
            host_type=host_type,
            placed_by=placed_by,
        )
        
        self._instances[instance.instance_id] = instance
        return instance
    
    def get_instance(self, instance_id: str) -> AssetInstance | None:
        return self._instances.get(instance_id)
    
    def list_instances(self, host_entity_id: str | None = None) -> list[AssetInstance]:
        if host_entity_id:
            return [i for i in self._instances.values() if i.host_entity_id == host_entity_id]
        return list(self._instances.values())
    
    def move_instance(self, instance_id: str, new_position: Point2D, 
                      new_rotation: float | None = None) -> bool:
        instance = self._instances.get(instance_id)
        if not instance:
            return False
        instance.position = new_position
        if new_rotation is not None:
            instance.rotation = new_rotation
        return True
    
    def remove_instance(self, instance_id: str) -> bool:
        if instance_id in self._instances:
            del self._instances[instance_id]
            return True
        return False
    
    def delete_asset(self, asset_id: str, force: bool = False) -> bool:
        """Delete asset from library."""
        if asset_id not in self._assets:
            return False
        
        # Check if any instances use this asset
        if not force and any(i.asset_id == asset_id for i in self._instances.values()):
            raise ValueError("Asset has placed instances. Use force=True to delete anyway.")
        
        asset = self._assets[asset_id]
        import shutil
        asset_dir = self.library_dir / asset_id
        if asset_dir.exists():
            shutil.rmtree(asset_dir)
        
        del self._assets[asset_id]
        return True


def create_asset_manager(library_dir: Path) -> AssetManager:
    return AssetManager(library_dir)