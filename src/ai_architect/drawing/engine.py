"""Drawing generation engine."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from uuid import uuid4

from ..core.entities import CAS, CGS, Rectangle2D
from ..core.cgs import CGSManager
from ..config.constants import (
    DRAWING_SCALES, DEFAULT_DRAWING_SCALE,
    LINE_WEIGHT_THIN, LINE_WEIGHT_MEDIUM, LINE_WEIGHT_THICK, LINE_WEIGHT_VERY_THICK,
)
from .types import DrawingSpec, DrawingResult, DrawingData, DrawingType, DrawingStatus
from .floorplan import FloorPlanDrawer
from .schedules import ScheduleGenerator
from .exporters import PDFExporter, DXFExporter


class DrawingEngine:
    """Main drawing generation engine."""
    
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.floorplan_drawer = FloorPlanDrawer()
        self.schedule_generator = ScheduleGenerator()
        self.pdf_exporter = PDFExporter()
        self.dxf_exporter = DXFExporter()
    
    def generate_drawing(self, spec: DrawingSpec, cas: CAS, cgs: CGS | None = None) -> DrawingResult:
        """Generate drawing from specification."""
        result = DrawingResult(spec=spec, status=DrawingStatus.GENERATING)
        
        try:
            if spec.drawing_type == DrawingType.FLOOR_PLAN:
                drawing_data = self.floorplan_drawer.draw_floor_plan(cas, cgs, spec)
            elif spec.drawing_type == DrawingType.DIMENSIONED_PLAN:
                drawing_data = self.floorplan_drawer.draw_dimensioned_plan(cas, cgs, spec)
            elif spec.drawing_type == DrawingType.WALL_LAYOUT:
                drawing_data = self.floorplan_drawer.draw_wall_layout(cas, cgs, spec)
            else:
                raise ValueError(f"Unsupported drawing type: {spec.drawing_type}")
            
            # Export to formats
            base_name = f"{spec.revision_id}_{spec.drawing_type.value}"
            
            # PDF export
            pdf_path = self.output_dir / f"{base_name}.pdf"
            self.pdf_exporter.export(drawing_data, pdf_path, spec)
            result.output_paths["pdf"] = pdf_path
            
            # DXF export
            dxf_path = self.output_dir / f"{base_name}.dxf"
            self.dxf_exporter.export(drawing_data, dxf_path, spec)
            result.output_paths["dxf"] = dxf_path
            
            result.status = DrawingStatus.COMPLETED
            
        except Exception as e:
            result.status = DrawingStatus.FAILED
            result.errors.append(str(e))
        
        return result
    
    def generate_schedules(self, cas: CAS, revision_id: str) -> dict[str, Path]:
        """Generate all schedules."""
        schedules = {}
        
        # Area schedule
        area_schedule = self.schedule_generator.generate_area_schedule(cas)
        area_path = self.output_dir / f"{revision_id}_area_schedule.pdf"
        self.pdf_exporter.export_schedule(area_schedule, area_path, "Area Schedule")
        schedules["area"] = area_path
        
        # Door schedule
        door_schedule = self.schedule_generator.generate_door_schedule(cas)
        door_path = self.output_dir / f"{revision_id}_door_schedule.pdf"
        self.pdf_exporter.export_schedule(door_schedule, door_path, "Door Schedule")
        schedules["door"] = door_path
        
        # Window schedule
        window_schedule = self.schedule_generator.generate_window_schedule(cas)
        window_path = self.output_dir / f"{revision_id}_window_schedule.pdf"
        self.pdf_exporter.export_schedule(window_schedule, window_path, "Window Schedule")
        schedules["window"] = window_path
        
        return schedules
    
    def generate_drawing_set(self, cas: CAS, cgs: CGS | None, 
                             revision_id: str, drawing_types: list[DrawingType] | None = None) -> list[DrawingResult]:
        """Generate complete drawing set."""
        if drawing_types is None:
            drawing_types = [
                DrawingType.FLOOR_PLAN,
                DrawingType.DIMENSIONED_PLAN,
                DrawingType.WALL_LAYOUT,
            ]
        
        results = []
        for dtype in drawing_types:
            spec = DrawingSpec(
                drawing_type=dtype,
                revision_id=revision_id,
            )
            result = self.generate_drawing(spec, cas, cgs)
            results.append(result)
        
        return results