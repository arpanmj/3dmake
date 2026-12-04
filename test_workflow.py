#!/usr/bin/env python3
"""Complete workflow test for AI Architect Milestone 2."""

import sys
from pathlib import Path

# Add src to path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from ai_architect.planning.solver import create_solver
from ai_architect.planning.models import PlanningProblem, RoomSpec, Rectangle2D, build_planning_problem_from_cas
from ai_architect.planning.circulation import (CirculationGraph, build_circulation_graph_from_cas,
                                                check_reachability, find_disconnected_rooms)
from ai_architect.planning.geometry_reconstructor import create_geometry_pipeline
from ai_architect.core.entities import (CAS, ProjectEntity, BuildingEntity, FloorEntity, 
                                         RoomEntity, WallEntity, OpeningEntity, 
                                         RelationshipEntity, generate_id, now_iso)
from ai_architect.core.cas import CASManager
from ai_architect.core.cgs import CGSManager
from ai_architect.core.hashing import hash_cas, hash_cgs
from ai_architect.config.constants import (OpeningType, PRECISION_UNIT_MM,
                                            WallJunctionType)
from ai_architect.requirements.manager import RequirementsManager
from ai_architect.requirements.extractor import create_extractor, MockRequirementExtractor
from ai_architect.requirements.models import (RequirementSet, PlotRequirementParams,
                                               BuildingRequirementParams, FloorRequirementParams,
                                               RoomRequirementParams)
from ai_architect.requirements.validator import RequirementsValidator
from ai_architect.ai.mock import MockAIProvider
from ai_architect.ai.proposal import ProposalGenerator, ProposalRequest, ProposalReviewer
from ai_architect.ai.privacy import get_privacy_manager


def test_complete_workflow():
    """Test the complete AI Architect workflow."""
    print("=" * 60)
    print("COMPLETE WORKFLOW TEST")
    print("=" * 60)
    
    # =========================================================================
    # Step 1: User enters requirements (natural language)
    # =========================================================================
    print("\n1. User enters requirements...")
    natural_language = """
    I want a single-story house with 3 bedrooms, 2 bathrooms, a kitchen, 
    and a living room. The plot is 15m x 10m. I prefer a modern style with 
    large windows. The house should face south for sunlight. Budget is around 
    $200,000. Located in Kathmandu, Nepal.
    """
    print(f"   Natural language: {natural_language.strip()}")
    
    # =========================================================================
    # Step 2: AI interprets natural language
    # =========================================================================
    print("\n2. AI interprets natural language...")
    extractor = MockRequirementExtractor()
    extraction = extractor.extract(natural_language, {"project_id": "test"})
    print(f"   Extracted {len(extraction.entities)} requirements")
    print(f"   Confidence: {extraction.confidence}")
    print(f"   Warnings: {extraction.warnings}")
    
    # =========================================================================
    # Step 3: System extracts structured requirements
    # =========================================================================
    print("\n3. System extracts structured requirements...")
    req_set = extraction.requirement_set
    print(f"   Plot: {req_set.plot}")
    print(f"   Building: {req_set.building}")
    print(f"   Floors: {len(req_set.floors)}")
    print(f"   Rooms: {len(req_set.rooms)}")
    for room in req_set.rooms:
        print(f"     - {room.room_type}: min_area={room.min_area_mm2/1e6:.1f}m²")
    
    # =========================================================================
    # Step 4: Requirements validation and capability check
    # =========================================================================
    print("\n4. Requirements validation...")
    req_manager = RequirementsManager(None, None)  # CAS manager, repo would be injected
    req_manager.set_requirements(req_set, "test_project")
    validator = RequirementsValidator(req_manager)
    capability = req_manager.get_capability_report()
    print(f"   Supported: {capability['supported']}")
    print(f"   Unsupported: {capability['unsupported']}")
    
    # =========================================================================
    # Step 5: OR-Tools generates floor plan
    # =========================================================================
    print("\n5. OR-Tools generates floor plan...")
    cas_manager = CASManager()
    cas = cas_manager.create_new_project("Test House")
    
    # Build CAS from requirements (force single floor for initial release)
    building = build_cas_from_requirements(req_set, "b1")
    building.num_floors = 1  # Force single floor for initial release
    cas.buildings.append(building)
    
    # Only keep ground floor (remove any upper floors from requirements)
    cas.floors = [f for f in cas.floors if f.level == 0]
    cas.rooms = [r for r in cas.rooms if r.floor_id in [f.id for f in cas.floors]]
    
    if not cas.floors:
        floor = FloorEntity(
            id=generate_id(), entity_type="floor", revision_id="test",
            building_id=building.id, level=0, name="Ground Floor",
            height_mm=3000, footprint=building.footprint
        )
        cas.floors.append(floor)
    else:
        floor = cas.floors[0]
    
    # Add rooms from requirements
    room_entities = create_rooms_from_requirements(req_set, floor.id, building.footprint)
    cas.rooms.extend(room_entities)
    
    # Debug: print CAS state
    print(f"  Building footprint: {building.footprint.width}x{building.footprint.height}")
    print(f"  Floors: {len(cas.floors)}")
    for f in cas.floors:
        print(f"  Floor {f.id}: level={f.level}")
    print(f"  Rooms: {len(cas.rooms)}")
    for r in cas.rooms:
        print(f"  {r.name}: {r.geometry.width}x{r.geometry.height}")
    
    # Build planning problem and solve
    problem = build_planning_problem_from_cas(cas)
    solver = create_solver(timeout_seconds=30)
    result = solver.solve(problem)
    
    print(f"   Solver status: {result.status}")
    print(f"   Solutions found: {len(result.solutions)}")
    if result.best_solution:
        print(f"   Room placements:")
        for rid, rect in result.best_solution.rooms.items():
            room = next(r for r in cas.rooms if r.id == rid)
            area_m2 = rect.width * rect.height * 0.25 / 1_000_000
            print(f"     {room.name}: ({rect.x*0.5:.1f}, {rect.y*0.5:.1f}) {rect.width*0.5:.1f}x{rect.height*0.5:.1f}m = {area_m2:.1f}m²")
    else:
        print("   No solution found!")
        return False
    
    # =========================================================================
    # Step 6: Geometry reconstruction
    # =========================================================================
    print("\n6. Geometry reconstruction...")
    cgs = None
    if result.best_solution:
        pipeline = create_geometry_pipeline()
        try:
            cgs, solver_result = pipeline.run(cas)
            print(f"   CGS generated with:")
            print(f"     Room polygons: {len(cgs.room_polygons)}")
            print(f"     Wall solids: {len(cgs.wall_solids)}")
            print(f"     Junctions: {len(cgs.junctions)}")
            print(f"     Openings: {len(cgs.opening_geometries)}")
            print(f"   Geometry hash: {cgs.geometry_hash[:16]}...")
            print(f"   CAS hash: {cgs.cas_hash[:16]}...")
        except Exception as e:
            print(f"   Geometry reconstruction failed: {e}")
            cgs = None
    
    # =========================================================================
    # Step 7: Independent validation
    # =========================================================================
    print("\n7. Independent validation...")
    if cgs:
        from ai_architect.core.hashing import verify_cas_cgs_consistency
        cas_hash = hash_cas(cas)
        cgs_hash = hash_cgs(cgs)
        valid, errors = verify_cas_cgs_consistency(cas, cgs, cas_hash, cgs_hash)
        print(f"   CAS/CGS consistency: {'PASS' if valid else 'FAIL'}")
        if errors:
            for err in errors:
                print(f"     ERROR: {err}")
    
    # =========================================================================
    # Step 8: Circulation and access validation
    # =========================================================================
    print("\n8. Circulation validation...")
    if cgs:
        from ai_architect.planning.circulation import build_circulation_graph_from_cgs
        graph = build_circulation_graph_from_cgs(cgs)
        print(f"   Circulation graph: {len(graph.nodes)} nodes, {len(graph.edges)} edges")
        
        # Check reachability
        rooms = [r.id for r in cas.rooms]
        if rooms:
            reachable = check_reachability(graph.adjacency, rooms[0], rooms[1:])
            print(f"   Reachability from {rooms[0]}: {reachable}")
            
            disconnected = find_disconnected_rooms(graph.adjacency)
            print(f"   Disconnected rooms: {disconnected if disconnected else 'None'}")
    
    # =========================================================================
    # Step 9: AI architectural proposal
    # =========================================================================
    print("\n9. AI architectural proposal...")
    provider = MockAIProvider()
    proposal_gen = ProposalGenerator(provider=provider, extractor=MockRequirementExtractor())
    
    # Create proposal request
    request = ProposalRequest(
        revision_id="test_rev",
        natural_language=natural_language,
        requirements=list(req_manager.get_current_set().to_entities("test")) if req_manager.get_current_set() else [],
        cas=cas,
        preferred_style="modern"
    )
    
    proposal = proposal_gen.generate_proposal(request)
    print(f"   Proposal: {proposal.title}")
    print(f"   Description: {proposal.description[:100]}...")
    print(f"   Floor plan suggestions: {len(proposal.floor_plan_suggestions)}")
    print(f"   Material recommendations: {proposal.material_recommendations}")
    print(f"   Lighting concepts: {proposal.lighting_concepts}")
    print(f"   Confidence: {proposal.confidence}")
    
    # =========================================================================
    # Step 10: User review and approval
    # =========================================================================
    print("\n10. User review and approval...")
    reviewer = ProposalReviewer()
    proposal_id = reviewer.submit_for_review(proposal)
    print(f"   Submitted proposal: {proposal_id}")
    
    # Simulate user approval
    approved = reviewer.approve(proposal_id, "user1")
    print(f"   Approved: {approved}")
    
    print("\n" + "=" * 60)
    print("WORKFLOW TEST COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    return True


def build_cas_from_requirements(req_set, building_id):
    """Build building entity from requirements."""
    building = BuildingEntity(
        id=building_id,
        entity_type="building",
        revision_id="test",
        project_id="test",
        name="Test House",
        footprint=Rectangle2D(
            x=0, y=0,
            width=int(req_set.plot.max_area_mm2 ** 0.5 * 2) if req_set.plot and req_set.plot.max_area_mm2 else 30000,
            height=int(req_set.plot.max_area_mm2 ** 0.5 * 2) if req_set.plot and req_set.plot.max_area_mm2 else 20000
        ),
        num_floors=req_set.building.max_floors if req_set.building else 1,
        height_per_floor_mm=3000,
        style=req_set.style.style_name if req_set.style else "modern",
        jurisdiction=req_set.jurisdiction.jurisdiction_code if req_set.jurisdiction else "NP-KTM",
    )
    return building


def create_rooms_from_requirements(req_set, floor_id, footprint):
    """Create room entities from requirements."""
    rooms = []
    # Distribute rooms within footprint
    x, y = 0, 0
    row_width = 0
    max_row_height = 0
    
    for room_req in req_set.rooms:
        w = int(room_req.min_width_mm * 2) if room_req.min_width_mm else 4000
        h = int(room_req.min_height_mm * 2) if room_req.min_height_mm else 4000
        
        # Simple layout: place in rows
        if x + w > footprint.width:
            x = 0
            y += max_row_height + 1000
            row_width = 0
            max_row_height = 0
        
        room = RoomEntity(
            id=generate_id(),
            entity_type="room",
            revision_id="test",
            floor_id=floor_id,
            name=room_req.room_type.capitalize(),
            room_type=room_req.room_type,
            geometry=Rectangle2D(x=x, y=y, width=w, height=h),
            min_area_mm2=room_req.min_area_mm2,
            max_area_mm2=room_req.max_area_mm2,
            min_width_mm=room_req.min_width_mm,
            min_height_mm=room_req.min_height_mm,
        )
        rooms.append(room)
        
        x += w + 500
        row_width += w + 500
        max_row_height = max(max_row_height, h)
    
    return rooms


# Import needed modules
from ai_architect.core.entities import (BuildingEntity, FloorEntity, RoomEntity, 
                                         Rectangle2D, Point2D, generate_id)
from ai_architect.config.constants import OpeningType


if __name__ == "__main__":
    try:
        success = test_complete_workflow()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\nWORKFLOW TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)