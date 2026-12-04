"""3D asset validation."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from dataclasses import dataclass, field

from ..core.entities import Rectangle2D
from ..config.constants import PRECISION_UNIT_MM


@dataclass
class ValidationResult:
    """Asset validation result."""
    valid: bool
    errors: list[str]
    warnings: list[str]
    metadata: dict[str, Any] = field(default_factory=dict)


def validate_asset(file_path: Path) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate 3D asset file.
    
    Returns (is_valid, errors, metadata).
    """
    errors = []
    warnings = []
    metadata = {}
    
    if not file_path.exists():
        return False, ["File not found"], {}
    
    suffix = file_path.suffix.lower()
    
    if suffix in [".gltf", ".glb"]:
        valid, errs, warns, meta = _validate_gltf(file_path)
    elif suffix in [".obj"]:
        valid, errs, warns, meta = _validate_obj(file_path)
    elif suffix in [".step", ".stp"]:
        valid, errs, warns, meta = _validate_step(file_path)
    elif suffix in [".fbx"]:
        valid, errs, warns, meta = _validate_fbx(file_path)
    elif suffix in [".dae"]:
        valid, errs, warns, meta = _validate_collada(file_path)
    else:
        return False, [f"Unsupported format: {suffix}"], {}
    
    errors.extend(errs)
    warnings.extend(warns)
    metadata.update(meta)
    
    return len(errors) == 0, errors, metadata


def _validate_gltf(file_path: Path) -> tuple[bool, list[str], list[str], dict]:
    """Validate glTF/GLB file."""
    errors = []
    warnings = []
    metadata = {}
    
    try:
        import json
        if file_path.suffix.lower() == ".glb":
            # Binary glTF - would need proper parser
            warnings.append("GLB binary validation limited")
            metadata["format"] = "glb"
        else:
            # JSON glTF
            with file_path.open() as f:
                data = json.load(f)
            
            # Check required fields
            if "asset" not in data:
                errors.append("Missing 'asset' field")
            if "scene" not in data and "scenes" not in data:
                errors.append("Missing scene definition")
            if "nodes" not in data:
                warnings.append("No nodes defined")
            if "meshes" not in data:
                warnings.append("No meshes defined")
            
            # Extract metadata
            metadata["format"] = "gltf"
            metadata["version"] = data.get("asset", {}).get("version", "2.0")
            metadata["generator"] = data.get("asset", {}).get("generator", "unknown")
            
            # Calculate bounding box from meshes
            if "meshes" in data and "accessors" in data and "bufferViews" in data:
                bbox = _compute_gltf_bbox(data)
                if bbox:
                    metadata["bounding_box"] = bbox
            
            # Materials
            if "materials" in data:
                metadata["materials"] = [
                    {"name": m.get("name", ""), "pbr": "pbrMetallicRoughness" in m}
                    for m in data["materials"]
                ]
    
    except json.JSONDecodeError:
        errors.append("Invalid JSON in glTF file")
    except Exception as e:
        errors.append(f"glTF validation error: {e}")
    
    return len(errors) == 0, errors, warnings, metadata


def _validate_obj(file_path: Path) -> tuple[bool, list[str], list[str], dict]:
    """Validate OBJ file."""
    errors = []
    warnings = []
    metadata = {"format": "obj"}
    
    try:
        vertices = []
        faces = []
        materials = []
        
        with file_path.open() as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                parts = line.split()
                if not parts:
                    continue
                
                if parts[0] == "v":
                    vertices.append([float(x) for x in parts[1:4]])
                elif parts[0] == "f":
                    face = [int(p.split("/")[0]) for p in parts[1:]]
                    faces.append(face)
                elif parts[0] == "mtllib":
                    materials.append(parts[1])
        
        metadata["vertex_count"] = len(vertices)
        metadata["face_count"] = len(faces)
        metadata["materials"] = materials
        
        if vertices:
            # Compute bounding box
            import numpy as np
            verts = np.array(vertices)
            min_vals = verts.min(axis=0)
            max_vals = verts.max(axis=0)
            metadata["bounding_box"] = {
                "min": min_vals.tolist(),
                "max": max_vals.tolist(),
                "center": ((min_vals + max_vals) / 2).tolist(),
            }
        
        if len(vertices) == 0:
            warnings.append("No vertices found")
        if len(faces) == 0:
            warnings.append("No faces found")
    
    except Exception as e:
        errors.append(f"OBJ validation error: {e}")
    
    return len(errors) == 0, errors, warnings, metadata


def _validate_step(file_path: Path) -> tuple[bool, list[str], list[str], dict]:
    """Validate STEP file."""
    errors = []
    warnings = []
    metadata = {"format": "step"}
    
    try:
        # Basic STEP validation - check header
        with file_path.open() as f:
            header = f.read(1000)
        
        if "ISO-10303-21" not in header:
            errors.append("Not a valid STEP file (missing ISO-10303-21 header)")
        
        if "FILE_SCHEMA" not in header:
            warnings.append("FILE_SCHEMA not found in header")
        
        metadata["has_header"] = True
    
    except Exception as e:
        errors.append(f"STEP validation error: {e}")
    
    return len(errors) == 0, errors, warnings, metadata


def _validate_fbx(file_path: Path) -> tuple[bool, list[str], list[str], dict]:
    """Validate FBX file."""
    errors = []
    warnings = []
    metadata = {"format": "fbx"}
    
    # FBX is binary - would need proper parser
    warnings.append("FBX validation limited - binary format")
    
    try:
        # Check magic bytes
        with file_path.open("rb") as f:
            header = f.read(27)
        
        if header.startswith(b"Kaydara FBX Binary"):
            metadata["version"] = "binary"
        elif header.startswith(b"; FBX"):
            metadata["version"] = "ascii"
        else:
            errors.append("Not a valid FBX file")
    
    except Exception as e:
        errors.append(f"FBX validation error: {e}")
    
    return len(errors) == 0, errors, warnings, metadata


def _validate_collada(file_path: Path) -> tuple[bool, list[str], list[str], dict]:
    """Validate COLLADA (.dae) file."""
    errors = []
    warnings = []
    metadata = {"format": "collada"}
    
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(file_path)
        root = tree.getroot()
        
        # Check COLLADA namespace
        if "collada" not in root.tag.lower():
            errors.append("Not a valid COLLADA file")
        
        metadata["version"] = root.get("version", "1.4.1")
        
        # Count geometries
        geometries = root.findall(".//{http://www.collada.org/2005/11/COLLADASchema}geometry")
        metadata["geometry_count"] = len(geometries)
    
    except ET.ParseError:
        errors.append("Invalid XML in COLLADA file")
    except Exception as e:
        errors.append(f"COLLADA validation error: {e}")
    
    return len(errors) == 0, errors, warnings, metadata


def _compute_gltf_bbox(data: dict) -> dict | None:
    """Compute bounding box from glTF data."""
    # Simplified - would need full buffer/accessor parsing
    return None


def validate_asset_for_placement(asset_metadata: Any, 
                                  target_room: Any,
                                  cas: Any) -> tuple[bool, list[str]]:
    """Validate asset is suitable for placement in target room."""
    errors = []
    
    # Check scale compatibility
    if asset_metadata.bounding_box:
        bbox = asset_metadata.bounding_box
        asset_width = (bbox["max"][0] - bbox["min"][0]) * asset_metadata.scale
        asset_depth = (bbox["max"][1] - bbox["min"][1]) * asset_metadata.scale
        asset_height = (bbox["max"][2] - bbox["min"][2]) * asset_metadata.scale
        
        room_width = target_room.geometry.width * 0.5
        room_depth = target_room.geometry.height * 0.5
        room_height = 3000  # Assume ceiling height
        
        if asset_width > room_width * 0.8:
            errors.append(f"Asset width ({asset_width:.0f}mm) too large for room ({room_width:.0f}mm)")
        if asset_depth > room_depth * 0.8:
            errors.append(f"Asset depth ({asset_depth:.0f}mm) too large for room ({room_depth:.0f}mm)")
        if asset_height > room_height * 0.9:
            errors.append(f"Asset height ({asset_height:.0f}mm) too tall for room ({room_height:.0f}mm)")
    
    # Check units
    if asset_metadata.units != "mm":
        errors.append(f"Asset uses {asset_metadata.units}, project uses mm")
    
    return len(errors) == 0, errors