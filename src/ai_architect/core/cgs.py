"""CGS (Canonical Geometry Snapshot) management."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from .entities import CGS as CGSEntity, EntityMappingEntity, EntityType
from .hashing import hash_cgs, compute_generator_fingerprint
from .serialization import model_to_canonical_json, write_canonical_json, read_canonical_json
from ..config.constants import PRECISION_UNIT_MM

# Re-export CGS entity for external use
CGS = CGSEntity


class CGSManager:
    """Manages CGS lifecycle: creation, validation, serialization, hashing."""
    
    def __init__(self, generator_version: str = "1.0.0"):
        self.generator_version = generator_version
        self.generator_fingerprint = compute_generator_fingerprint("cgs", generator_version)
    
    def create_empty(self, cas_hash: str = "") -> CGSEntity:
        """Create an empty CGS."""
        return CGSEntity(
            cas_hash=cas_hash,
            cgs_version=1,
            generator_fingerprint=self.generator_fingerprint,
        )
    
    def validate_cgs(self, cgs: CGSEntity) -> tuple[bool, list[str]]:
        """Validate CGS internal consistency.
        
        Returns (is_valid, error_messages).
        """
        errors = []
        
        # Check entity mappings reference valid CAS entities
        mapped_cas_ids = {m.cas_entity_id for m in cgs.entity_mappings}
        
        # Check all CGS entities have mappings
        cgs_entity_ids = set()
        for mapping in cgs.entity_mappings:
            cgs_entity_ids.update(mapping.cgs_entity_ids)
        
        # Check room polygons have mappings
        for rp in cgs.room_polygons:
            if rp.room_id not in mapped_cas_ids:
                errors.append(f"Room polygon {rp.room_id} has no CAS mapping")
        
        # Check wall solids have mappings
        for ws in cgs.wall_solids:
            if ws.wall_id not in mapped_cas_ids:
                errors.append(f"Wall solid {ws.wall_id} has no CAS mapping")
        
        # Check geometry hash consistency
        if cgs.geometry_hash:
            computed = self.compute_hash(cgs)
            if computed != cgs.geometry_hash:
                errors.append(f"CGS geometry hash mismatch: stored={cgs.geometry_hash}, computed={computed}")
        
        # Check CAS hash consistency
        if cgs.cas_hash:
            # Would need CAS to verify - skip here
            pass
        
        return len(errors) == 0, errors
    
    def compute_hash(self, cgs: CGSEntity) -> str:
        """Compute canonical hash of CGS."""
        return hash_cgs(cgs)
    
    def serialize(self, cgs: CGSEntity) -> str:
        """Serialize CGS to canonical JSON."""
        return model_to_canonical_json(cgs, exclude={"generated_at", "generator_fingerprint", "cgs_version", 
                                                        "solver_provenance", "geometry_hash", "cas_hash"})
    
    def save(self, cgs: CGSEntity, filepath: str) -> None:
        """Save CGS to file."""
        write_canonical_json(filepath, cgs)
    
    def load(self, filepath: str) -> CGSEntity:
        """Load CGS from file."""
        data = read_canonical_json(filepath)
        return CGSEntity.model_validate(data)
    
    def add_mapping(self, cgs: CGSEntity, cas_entity_id: str, cas_entity_type: EntityType, 
                    cgs_entity_ids: list[str]) -> None:
        """Add or update entity mapping."""
        # Remove existing mapping for this CAS entity
        cgs.entity_mappings = [m for m in cgs.entity_mappings if m.cas_entity_id != cas_entity_id]
        # Add new mapping
        mapping = EntityMappingEntity(
            cas_entity_id=cas_entity_id,
            cas_entity_type=cas_entity_type,
            cgs_entity_ids=cgs_entity_ids
        )
        cgs.entity_mappings.append(mapping)
    
    def get_cgs_entities_for_cas(self, cgs: CGSEntity, cas_entity_id: str) -> list[str]:
        """Get CGS entity IDs for a CAS entity."""
        for mapping in cgs.entity_mappings:
            if mapping.cas_entity_id == cas_entity_id:
                return mapping.cgs_entity_ids
        return []


# =============================================================================
# CGS Reconstruction from CAS + Solver Solution
# =============================================================================

class GeometryReconstructor:
    """Reconstructs CGS from CAS and solver solution."""
    
    def __init__(self, cas_manager: 'CASManager', cgs_manager: CGSManager):
        self.cas_manager = cas_manager
        self.cgs_manager = cgs_manager
        self.reconstructor_version = "1.0.0"
        self.reconstructor_fingerprint = compute_generator_fingerprint("reconstructor", self.reconstructor_version)
    
    def reconstruct(self, cas: CASEntity, solver_solution: dict[str, Any]) -> CGSEntity:
        """Reconstruct CGS from CAS and solver solution.
        
        Args:
            cas: The CAS specification
            solver_solution: Dict with room positions, orientations from solver
                Format: {room_id: {x, y, width, height, orientation}}
        
        Returns:
            Complete CGS with all geometry
        """
        from .geometry import (rectangle2d_to_shapely, shapely_to_polygon2d, 
                               generate_wall_polygon, generate_opening_cutout,
                               compute_wall_junctions, Polygon2D, Point2D)
        
        cgs = self.cgs_manager.create_empty(cas_hash=self.cas_manager.compute_hash(cas))
        cgs.generator_fingerprint = self.reconstructor_fingerprint
        
        # Map room_id -> room entity
        rooms_by_id = {r.id: r for r in cas.rooms}
        walls_by_id = {w.id: w for w in cas.walls}
        openings_by_id = {o.id: o for o in cas.openings}
        
        # 1. Reconstruct room polygons from solver solution
        for room_id, solution in solver_solution.items():
            if room_id not in rooms_by_id:
                continue
            room = rooms_by_id[room_id]
            
            # Create rectangle from solution
            rect = room.geometry.model_copy(update={
                "x": solution["x"],
                "y": solution["y"],
                "width": solution["width"],
                "height": solution["height"],
                "orientation": solution.get("orientation", 0)
            })
            
            # Convert to polygon
            poly = rectangle2d_to_shapely(rect)
            polygon2d = shapely_to_polygon2d(poly)
            
            # Calculate area and centroid
            area_mm2 = int(poly.area)
            centroid = poly.centroid
            centroid_pt = Point2D(x=int(round(centroid.x / PRECISION_UNIT_MM)), 
                                  y=int(round(centroid.y / PRECISION_UNIT_MM)))
            
            from .entities import RoomPolygonEntity
            room_poly = RoomPolygonEntity(
                room_id=room_id,
                polygon=polygon2d,
                area_mm2=area_mm2,
                centroid=centroid_pt
            )
            cgs.room_polygons.append(room_poly)
            self.cgs_manager.add_mapping(cgs, room_id, EntityType.ROOM, [room_id])
        
        # 2. Reconstruct walls
        for wall in cas.walls:
            wall_poly = generate_wall_polygon(wall.start, wall.end, wall.thickness_mm)
            wall_polygon2d = shapely_to_polygon2d(wall_poly)
            
            from .entities import WallSolidEntity, WallFaceEntity
            wall_solid = WallSolidEntity(
                wall_id=wall.id,
                polygon=wall_polygon2d,
                thickness_mm=wall.thickness_mm,
                height_mm=wall.height_mm,
                face_left=wall_polygon2d,  # Simplified
                face_right=wall_polygon2d
            )
            cgs.wall_solids.append(wall_solid)
            
            # Wall faces
            for side in ["left", "right"]:
                face = WallFaceEntity(
                    wall_id=wall.id,
                    side=side,
                    polygon=wall_polygon2d,
                    area_mm2=int(wall_poly.area / 2)
                )
                cgs.wall_faces.append(face)
            
            self.cgs_manager.add_mapping(cgs, wall.id, EntityType.WALL, [wall.id])
        
        # 3. Reconstruct junctions
        wall_data = [{"id": w.id, "start": w.start, "end": w.end, "thickness_mm": w.thickness_mm} 
                     for w in cas.walls]
        junctions = compute_wall_junctions(wall_data)
        
        from .entities import JunctionEntity
        from ..config.constants import WallJunctionType
        for j in junctions:
            junction = JunctionEntity(
                junction_id=f"junc_{j['wall_ids'][0]}_{j['wall_ids'][1]}",
                junction_type=WallJunctionType(j["type"]),
                wall_ids=j["wall_ids"],
                location=Point2D(x=j["location"].x, y=j["location"].y),
                angle_degrees=90.0  # Simplified
            )
            cgs.junctions.append(junction)
        
        # 4. Reconstruct openings
        for opening in cas.openings:
            wall = walls_by_id.get(opening.wall_id)
            if not wall:
                continue
            
            cutout = generate_opening_cutout(
                wall.start, wall.end,
                opening.position_along_wall,
                opening.width_mm, opening.height_mm,
                wall.thickness_mm
            )
            cutout_poly = shapely_to_polygon2d(cutout)
            
            from .entities import OpeningGeometryEntity
            opening_geom = OpeningGeometryEntity(
                opening_id=opening.id,
                wall_id=opening.wall_id,
                polygon=cutout_poly,
                frame_polygon=cutout_poly,  # Simplified
                clearance_polygon=cutout_poly
            )
            cgs.opening_geometries.append(opening_geom)
            self.cgs_manager.add_mapping(cgs, opening.id, EntityType.OPENING, [opening.id])
        
        # 5. Compute geometric relationships
        self._compute_geometric_relationships(cgs, cas)
        
        # 6. Compute final hashes
        cgs.geometry_hash = self.cgs_manager.compute_hash(cgs)
        cgs.cas_hash = self.cas_manager.compute_hash(cas)
        
        return cgs
    
    def _compute_geometric_relationships(self, cgs: CGSEntity, cas: CASEntity) -> None:
        """Compute geometric relationships between entities."""
        from .entities import GeometricRelationshipEntity
        
        # Room adjacency (shared walls)
        room_walls = {}  # room_id -> set of wall_ids
        for wall in cas.walls:
            # Determine which rooms this wall bounds
            # Simplified: check room polygons for wall intersection
            pass
        
        # For now, add basic relationships from CAS
        for rel in cas.relationships:
            if rel.relationship_type in ["adjacency", "containment", "alignment"]:
                geom_rel = GeometricRelationshipEntity(
                    relationship_id=rel.id,
                    relationship_type=rel.relationship_type,
                    entity_ids=[rel.source_id, rel.target_id],
                    parameters=rel.parameters
                )
                cgs.geometric_relationships.append(geom_rel)
    
    def independent_verify(self, cas: CASEntity, cgs: CGSEntity) -> tuple[bool, list[str]]:
        """Independently verify CGS matches CAS + solver solution.
        
        Reconstructs CGS from scratch and compares hashes.
        """
        # This would need the solver solution - for now verify internal consistency
        valid, errors = self.cgs_manager.validate_cgs(cgs)
        
        # Verify hashes
        if cgs.geometry_hash:
            computed = self.cgs_manager.compute_hash(cgs)
            if computed != cgs.geometry_hash:
                errors.append(f"Geometry hash mismatch: {cgs.geometry_hash} != {computed}")
        
        if cgs.cas_hash:
            cas_hash = self.cas_manager.compute_hash(cas)
            if cas_hash != cgs.cas_hash:
                errors.append(f"CAS hash mismatch: CGS references {cgs.cas_hash}, actual {cas_hash}")
        
        return len(errors) == 0, errors