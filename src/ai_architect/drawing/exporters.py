"""PDF and DXF exporters for drawings."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .engine import DrawingData, DrawingSpec


class BaseExporter(ABC):
    """Base class for drawing exporters."""
    
    @abstractmethod
    def export(self, drawing: DrawingData, filepath: Path, spec: DrawingSpec) -> None:
        pass


@dataclass
class ExportEntity:
    """Generic drawing entity for export."""
    entity_type: str  # line, rect, circle, arc, text, hatch
    layer: str
    style: dict[str, Any]
    geometry: dict[str, Any]


class PDFExporter:
    """Export drawings to PDF using reportlab."""
    
    def __init__(self):
        try:
            from reportlab.lib.pagesizes import A4, A3, A2, A1, A0, landscape, portrait
            from reportlab.lib.units import mm
            from reportlab.lib.colors import HexColor, black, white
            from reportlab.pdfgen import canvas
            from reportlab.platypus import Table, TableStyle
            from reportlab.lib import colors
        except ImportError:
            raise RuntimeError("reportlab not installed. Install with: pip install reportlab")
        
        self._page_sizes = {
            "A4": A4, "A3": A3, "A2": A2, "A1": A1, "A0": A0,
        }
        self._landscape = landscape
        self._portrait = portrait
        self._mm = mm
        self._HexColor = HexColor
        self._black = black
        self._white = white
        self._canvas_cls = canvas
        self._Table = Table
        self._TableStyle = TableStyle
        self._colors = colors
    
    def export(self, drawing: DrawingData, filepath: Path, spec: DrawingSpec) -> None:
        """Export drawing to PDF."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        # Determine page size
        page_size = self._page_sizes.get(spec.paper_size, A3)
        if spec.orientation == "landscape":
            page_size = self._landscape(page_size)
        else:
            page_size = self._portrait(page_size)
        
        c = self._canvas_cls(str(filepath), pagesize=page_size)
        width, height = page_size
        
        # Scale factor: 1 precision unit = 0.5mm real = 0.5 * (1000/scale) mm on paper
        # At 1:100, 1 precision unit = 5mm on paper
        unit_mm = 1000 / spec.scale
        
        # Set up coordinate system (origin at bottom-left)
        c.translate(20 * mm, 20 * mm)  # Margins
        
        # Draw layers
        for layer_name, entities in drawing.layers.items():
            for entity in entities:
                self._draw_entity(c, entity, unit_mm)
        
        # Draw dimensions
        for dim in drawing.dimensions:
            self._draw_dimension(c, dim, unit_mm)
        
        # Draw annotations
        for ann in drawing.annotations:
            self._draw_annotation(c, ann, unit_mm)
        
        # Draw title block
        self._draw_title_block(c, drawing.title_block, width, height, spec)
        
        c.save()
    
    def _draw_entity(self, c: Any, entity: dict, unit_mm: float) -> None:
        """Draw single entity."""
        etype = entity.get("type")
        style = entity.get("style", {})
        
        # Set style
        line_color = style.get("line_color", "#000000")
        line_weight = style.get("line_weight", 0.25)
        fill_color = style.get("fill_color")
        line_type = style.get("line_type", "solid")
        
        c.setStrokeColor(self._HexColor(line_color))
        c.setLineWidth(line_weight)
        
        if line_type == "dashed":
            c.setDash([5, 5])
        elif line_type == "dotted":
            c.setDash([2, 2])
        else:
            c.setDash([])
        
        if fill_color:
            c.setFillColor(self._HexColor(fill_color))
        
        if etype == "rectangle":
            x, y = entity["x"] * unit_mm, entity["y"] * unit_mm
            w, h = entity["width"] * unit_mm, entity["height"] * unit_mm
            if fill_color:
                c.rect(x, y, w, h, fill=1, stroke=1)
            else:
                c.rect(x, y, w, h, fill=0, stroke=1)
        
        elif etype == "line":
            x1, y1 = entity["x1"] * unit_mm, entity["y1"] * unit_mm
            x2, y2 = entity["x2"] * unit_mm, entity["y2"] * unit_mm
            c.line(x1, y1, x2, y2)
        
        elif etype == "arc":
            cx, cy = entity["cx"] * unit_mm, entity["cy"] * unit_mm
            r = entity["radius"] * unit_mm
            c.arc(cx - r, cy - r, cx + r, cy + r, 
                  entity["start_angle"], entity["end_angle"])
        
        elif etype == "hatch":
            # Simplified hatch - draw diagonal lines
            pass
    
    def _draw_dimension(self, c: Any, dim: dict, unit_mm: float) -> None:
        """Draw dimension line."""
        style = dim.get("style", {})
        c.setStrokeColor(self._HexColor(style.get("line_color", "#000000")))
        c.setLineWidth(style.get("line_weight", 0.13))
        c.setFont("Helvetica", 8)
        
        if dim["type"] == "linear":
            x1, y1 = dim["x1"] * unit_mm, dim["y1"] * unit_mm
            x2, y2 = dim["x2"] * unit_mm, dim["y2"] * unit_mm
            
            # Dimension line
            c.line(x1, y1, x2, y1)
            
            # Extension lines
            ext_len = 5 * mm
            c.line(x1, y1 - ext_len, x1, y1 + ext_len)
            c.line(x2, y2 - ext_len, x2, y2 + ext_len)
            
            # Text
            text = dim.get("text", "")
            text_x = (x1 + x2) / 2
            text_y = y1 + 8 * mm
            c.drawCentredString(text_x, text_y, text)
    
    def _draw_annotation(self, c: Any, ann: dict, unit_mm: float) -> None:
        """Draw annotation text."""
        style = ann.get("style", {})
        c.setFillColor(self._HexColor(style.get("line_color", "#000000")))
        c.setFont("Helvetica", style.get("font_size", 10))
        
        x, y = ann["x"] * unit_mm, ann["y"] * unit_mm
        text = ann["text"]
        align = ann.get("alignment", "left")
        
        if align == "center":
            c.drawCentredString(x, y, text)
        elif align == "right":
            c.drawRightString(x, y, text)
        else:
            c.drawString(x, y, text)
    
    def _draw_title_block(self, c: Any, title_block: dict, width: float, height: float, spec: DrawingSpec) -> None:
        """Draw title block."""
        from reportlab.lib.units import mm
        
        c.setFont("Helvetica-Bold", 14)
        c.drawString(20 * mm, height - 20 * mm, title_block.get("project", "AI Architect Project"))
        
        c.setFont("Helvetica", 10)
        c.drawString(20 * mm, height - 30 * mm, f"Drawing: {title_block.get('drawing', 'Floor Plan')}")
        c.drawString(20 * mm, height - 40 * mm, f"Scale: 1:{title_block.get('scale', 100)}")
        c.drawString(20 * mm, height - 50 * mm, f"Date: {title_block.get('date', '')}")
        c.drawString(20 * mm, height - 60 * mm, f"Rev: {title_block.get('revision', '')}")


class DXFExporter:
    """Export drawings to DXF using ezdxf."""
    
    def __init__(self):
        try:
            import ezdxf
            from ezdxf.units import MM
        except ImportError:
            raise RuntimeError("ezdxf not installed. Install with: pip install ezdxf")
        
        self._ezdxf = ezdxf
        self._MM = MM
    
    def export(self, drawing: DrawingData, filepath: Path, spec: DrawingSpec) -> None:
        """Export drawing to DXF."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        doc = self._ezdxf.new("R2018")
        doc.units = self._MM
        msp = doc.modelspace()
        
        # Scale factor
        unit_mm = 1000 / spec.scale
        
        # Create layers
        for layer_name in drawing.layers:
            doc.layers.new(name=layer_name)
        
        # Draw entities
        for layer_name, entities in drawing.layers.items():
            for entity in entities:
                self._draw_entity(msp, entity, unit_mm, layer_name)
        
        # Draw dimensions
        for dim in drawing.dimensions:
            self._draw_dimension(msp, dim, unit_mm)
        
        # Draw annotations
        for ann in drawing.annotations:
            self._draw_annotation(msp, ann, unit_mm)
        
        doc.saveas(str(filepath))
    
    def _draw_entity(self, msp: Any, entity: dict, unit_mm: float, layer: str) -> None:
        etype = entity.get("type")
        style = entity.get("style", {})
        
        attribs = {"layer": layer}
        if style.get("line_color"):
            # Convert hex color to DXF color index (simplified)
            attribs["color"] = self._hex_to_dxf_color(style["line_color"])
        
        if etype == "rectangle":
            x, y = entity["x"] * unit_mm, entity["y"] * unit_mm
            w, h = entity["width"] * unit_mm, entity["height"] * unit_mm
            msp.add_lwpolyline([
                (x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)
            ], dxfattribs=attribs)
        
        elif etype == "line":
            x1, y1 = entity["x1"] * unit_mm, entity["y1"] * unit_mm
            x2, y2 = entity["x2"] * unit_mm, entity["y2"] * unit_mm
            msp.add_line((x1, y1), (x2, y2), dxfattribs=attribs)
        
        elif etype == "arc":
            cx, cy = entity["cx"] * unit_mm, entity["cy"] * unit_mm
            r = entity["radius"] * unit_mm
            msp.add_arc((cx, cy), r, entity["start_angle"], entity["end_angle"],
                       dxfattribs=attribs)
    
    def _draw_dimension(self, msp: Any, dim: dict, unit_mm: float) -> None:
        if dim["type"] == "linear":
            x1, y1 = dim["x1"] * unit_mm, dim["y1"] * unit_mm
            x2, y2 = dim["x2"] * unit_mm, dim["y2"] * unit_mm
            
            # Add linear dimension
            msp.add_linear_dim(
                base=(x1, y1 + 5),
                p1=(x1, y1),
                p2=(x2, y2),
                angle=0,
                dimstyle="Standard",
            )
    
    def _draw_annotation(self, msp: Any, ann: dict, unit_mm: float) -> None:
        x, y = ann["x"] * unit_mm, ann["y"] * unit_mm
        text = ann["text"]
        msp.add_text(text, dxfattribs={
            "insert": (x, y),
            "height": 2.5,
            "layer": "annotations",
        })
    
    def _hex_to_dxf_color(self, hex_color: str) -> int:
        """Convert hex color to DXF color index (approximate)."""
        color_map = {
            "#000000": 7,    # Black/White
            "#FF0000": 1,    # Red
            "#FFFF00": 2,    # Yellow
            "#00FF00": 3,    # Green
            "#00FFFF": 4,    # Cyan
            "#0000FF": 5,    # Blue
            "#FF00FF": 6,    # Magenta
            "#333333": 8,    # Dark gray
            "#666666": 8,
            "#999999": 8,
            "#CCCCCC": 8,
            "#0066CC": 5,    # Blue
        }
        return color_map.get(hex_color.upper(), 7)


def create_pdf_exporter() -> PDFExporter:
    return PDFExporter()


def create_dxf_exporter() -> DXFExporter:
    return DXFExporter()