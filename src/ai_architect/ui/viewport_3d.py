"""3D Viewport with PyVista integration."""

from __future__ import annotations

from typing import Any, Optional
from pathlib import Path

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QComboBox, QHBoxLayout
from PySide6.QtCore import Qt, Signal, Slot, QTimer
from PySide6.QtGui import QPainter, QColor, QFont, QPixmap, QImage

# Try to import PyVista for 3D rendering
try:
    import pyvista as pv
    from pyvistaqt import QtInteractor
    HAS_PYVISTA = True
except ImportError:
    HAS_PYVISTA = False
    pv = None
    QtInteractor = None

from ..core.entities import CAS, CGS, Rectangle2D, Point2D
from ..core.cgs import CGSManager
from ..core.geometry import Rectangle2D as CoreRectangle2D, Point2D as CorePoint2D
from ..core.hashing import hash_cgs
from ..cad.adapter import FreeCADAdapter
from ..cad.verification import verify_fcstd_file
from ..config.constants import PRECISION_UNIT_MM


class Viewport3D(QWidget):
    """3D viewport with PyVista integration."""
    
    selectionChanged = Signal(list)  # List of selected entity IDs
    cameraChanged = Signal(dict)     # Camera position/orientation
    modelLoaded = Signal(str)        # FCStd file loaded
    
    def __init__(self):
        super().__init__()
        
        self.setMinimumSize(400, 300)
        
        self.cas: Any = None
        self.cgs: Any = None
        self.current_revision_id: str = ""
        self.current_fcstd_path: Path | None = None
        
        self.freecad_adapter: Any = None
        self.cgs_manager = CGSManager()
        
        self._setup_ui()
        
        if HAS_PYVISTA and hasattr(self, 'plotter'):
            self._init_pyvista()
        else:
            self._init_placeholder()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Toolbar
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self._refresh)
        toolbar.addWidget(self.btn_refresh)
        
        self.btn_load_fcstd = QPushButton("Load FCStd")
        self.btn_load_fcstd.clicked.connect(self._load_fcstd)
        toolbar.addWidget(self.btn_load_fcstd)
        
        self.btn_verify = QPushButton("Verify FCStd")
        self.btn_verify.clicked.connect(self._verify_fcstd)
        toolbar.addWidget(self.btn_verify)
        
        toolbar.addStretch()
        
        self.view_mode = QComboBox()
        self.view_mode.addItems(["Perspective", "Top", "Front", "Right", "Isometric"])
        self.view_mode.currentTextChanged.connect(self._on_view_mode_changed)
        toolbar.addWidget(QLabel("View:"))
        toolbar.addWidget(self.view_mode)
        
        self.render_mode = QComboBox()
        self.render_mode.addItems(["Surface", "Wireframe", "Points"])
        self.render_mode.currentTextChanged.connect(self._on_render_mode_changed)
        toolbar.addWidget(QLabel("Render:"))
        toolbar.addWidget(self.render_mode)
        
        # Main content area
        self.content_stack = QWidget()
        content_layout = QVBoxLayout(self.content_stack)
        content_layout.setContentsMargins(0, 0, 0, 0)
        
        if HAS_PYVISTA:
            self.plotter = QtInteractor(self.content_stack)
            self.plotter.set_background("#1a1a1a")
            content_layout.addWidget(self.plotter.interactor)
        else:
            self.placeholder_label = QLabel("3D Viewport\n(PyVista not installed - install with: pip install pyvista pyvistaqt)")
            self.placeholder_label.setAlignment(Qt.AlignCenter)
            self.placeholder_label.setStyleSheet("color: #888; font-size: 14px; background-color: #1a1a1a;")
            self.placeholder_label.setAlignment(Qt.AlignCenter)
            content_layout.addWidget(self.placeholder_label)
        
        layout.addWidget(self.content_stack, 1)
        
        # Status bar
        status_layout = QHBoxLayout()
        self.status_label = QLabel("Ready")
        status_layout.addWidget(self.status_label)
        status_layout.addStretch()
        self.entity_count_label = QLabel("Entities: 0")
        status_layout.addWidget(self.entity_count_label)
        layout.addLayout(status_layout)
    
    def _init_pyvista(self) -> None:
        """Initialize PyVista scene."""
        if not HAS_PYVISTA or not hasattr(self, 'plotter'):
            return
        
        # Set up default camera
        self.plotter.camera_position = 'iso'
        self.plotter.enable_anti_aliasing()
        self.plotter.enable_eye_dome_lighting()
        self.plotter.show_grid()
        self.plotter.set_background("#1a1a1a", top="#2a2a2a")
        
        # Enable picking only if not already enabled
        try:
            self.plotter.enable_point_picking(
                callback=self._on_pick,
                show_message=False
            )
        except Exception as e:
            pass  # Picking already enabled
        
        try:
            self.plotter.enable_cell_picking(
                callback=self._on_cell_pick,
                show_message=False
            )
        except Exception:
            pass  # Picking already enabled
        
        # Add axes
        self.plotter.add_axes(line_width=2)
        
        # Add orientation widget (requires an actor)
        try:
            self.plotter.add_orientation_widget()
        except TypeError:
            pass  # Some PyVista versions require an actor argument
    
    def _init_placeholder(self) -> None:
        """Initialize placeholder when PyVista not available."""
        pass
    
    def set_cas_cgs(self, cas: Any, cgs: Any, revision_id: str) -> None:
        """Set CAS/CGS context."""
        self.cas = cas
        self.cgs = cgs
        self.current_revision_id = revision_id
        
        if HAS_PYVISTA and hasattr(self, 'plotter'):
            self._render_from_cgs()
    
    def _render_from_cgs(self) -> None:
        """Render 3D scene from CGS data."""
        if not HAS_PYVISTA or not hasattr(self, 'plotter') or not self.cgs:
            return
        
        self.plotter.clear()
        self._init_pyvista()
        
        if not self.cgs:
            return
        
        entity_count = 0
        
        # Render room polygons as floor slabs
        for room_poly in self.cgs.room_polygons:
            if room_poly.polygon and room_poly.polygon.points:
                points = [(p.x * 0.5, p.y * 0.5, 0) for p in room_poly.polygon.points]
                # Close polygon
                if points[0] != points[-1]:
                    points.append(points[0])
                
                # Create floor mesh
                import numpy as np
                import pyvista as pv
                floor = pv.PolyData(np.array(points, dtype=np.float32))
                if floor.n_points >= 3:
                    try:
                        floor = floor.delaunay_2d()
                        self.plotter.add_mesh(floor, color='#e0e0e0', opacity=0.8, 
                                            show_edges=True, edge_color='#888888')
                        entity_count += 1
                    except Exception:
                        pass
        
        # Render wall solids
        for wall_solid in self.cgs.wall_solids:
            if wall_solid.polygon and wall_solid.polygon.points:
                points = [(p.x * 0.5, p.y * 0.5, 0) for p in wall_solid.polygon.points]
                if points[0] != points[-1]:
                    points.append(points[0])
                
                import numpy as np
                import pyvista as pv
                wall_base = pv.PolyData(np.array(points, dtype=np.float32))
                if wall_base.n_points >= 3:
                    try:
                        wall_base = wall_base.delaunay_2d()
                        wall_mesh = wall_base.extrude((0, 0, wall_solid.height_mm * 0.5 / 1000.0))
                        self.plotter.add_mesh(wall_mesh, color='#888888', opacity=0.9, 
                                            show_edges=True, edge_color='#555555')
                        entity_count += 1
                    except Exception:
                        pass
        
        # Render openings as cutouts (visual only)
        for opening in self.cgs.opening_geometries:
            if opening.polygon and opening.polygon.points:
                points = [(p.x * 0.5, p.y * 0.5, 0) for p in opening.polygon.points]
                if points[0] != points[-1]:
                    points.append(points[0])
                
                import numpy as np
                import pyvista as pv
                opening_base = pv.PolyData(np.array(points, dtype=np.float32))
                if opening_base.n_points >= 3:
                    try:
                        opening_base = opening_base.delaunay_2d()
                        opening_mesh = opening_base.extrude((0, 0, 2.5))  # 2.5m height
                        self.plotter.add_mesh(opening_mesh, color='#444444', opacity=0.7)
                        entity_count += 1
                    except Exception:
                        pass
        
        # Update entity count
        self.entity_count_label.setText(f"Entities: {entity_count}")
        
        # Reset camera
        self.plotter.reset_camera()
        self.plotter.camera_position = 'iso'
    
    def _refresh(self) -> None:
        """Refresh the 3D view."""
        if self.cgs:
            self._render_from_cgs()
    
    def _load_fcstd(self) -> None:
        """Load FCStd file."""
        from PySide6.QtWidgets import QFileDialog
        
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Load FreeCAD Model",
            str(Path.home()),
            "FreeCAD Files (*.fcstd)"
        )
        
        if not file_path:
            return
        
        self.current_fcstd_path = Path(file_path)
        self._load_fcstd_file(file_path)
    
    def _load_fcstd_file(self, file_path: str) -> None:
        """Load and display FCStd file."""
        self.status_label.setText(f"Loading {file_path}...")
        
        # Use FreeCAD adapter to load
        try:
            from ..cad.adapter import create_freecad_adapter
            adapter = create_freecad_adapter()
            
            # Open document
            if adapter.process.send_command("open_document", {"filepath": file_path}):
                # Extract geometry
                result = adapter.process.send_command("extract_geometry", {})
                if result.success:
                    # Render extracted geometry
                    self._render_freecad_geometry(result.result)
                    self.modelLoaded.emit(file_path)
                    self.status_label.setText(f"Loaded: {file_path}")
                else:
                    self.status_label.setText(f"Failed to extract geometry: {result.error}")
            else:
                self.status_label.setText("Failed to open document")
        except Exception as e:
            self.status_label.setText(f"Error loading FCStd: {e}")
    
    def _render_freecad_geometry(self, geometry_data: dict) -> None:
        """Render geometry from FreeCAD."""
        if not HAS_PYVISTA or not hasattr(self, 'plotter'):
            return
        
        self.plotter.clear()
        self._init_pyvista()
        
        entity_count = 0
        
        # Render walls
        for wall_data in geometry_data.get('walls', []):
            # Create wall mesh from FreeCAD data
            pass
        
        # Render slabs
        for slab_data in geometry_data.get('slabs', []):
            pass
        
        # Render openings
        for opening_data in geometry_data.get('openings', []):
            pass
        
        self.entity_count_label.setText(f"Entities: {entity_count}")
        self.plotter.reset_camera()
        self.plotter.camera_position = 'iso'
    
    def _verify_fcstd(self) -> None:
        """Verify FCStd file against CAS/CGS."""
        if not self.current_fcstd_path:
            from PySide6.QtWidgets import QFileDialog
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Select FCStd to Verify",
                str(Path.home()),
                "FreeCAD Files (*.fcstd)"
            )
            if not file_path:
                return
            self.current_fcstd_path = Path(file_path)
        
        if not self.cas or not self.cgs:
            self.status_label.setText("CAS/CGS required for verification")
            return
        
        self.status_label.setText("Verifying FCStd...")
        
        try:
            from ..cad.verification import verify_fcstd_file
            cas_hash = self.cas.cas_hash if hasattr(self.cas, 'cas_hash') else ""
            cgs_hash = self.cgs.cgs_hash if hasattr(self.cgs, 'cgs_hash') else ""
            
            result = verify_fcstd_file(self.current_fcstd_path, cas_hash, cgs_hash)
            
            if result.valid:
                self.status_label.setText("FCStd verification PASSED")
            else:
                errors = "\n".join(result.geometry_errors + result.dimension_errors + result.mapping_errors)
                self.status_label.setText(f"FCStd verification FAILED: {errors[:100]}")
        except Exception as e:
            self.status_label.setText(f"Verification error: {e}")
    
    def _on_view_mode_changed(self, mode: str) -> None:
        """Change view mode."""
        if not HAS_PYVISTA or not hasattr(self, 'plotter'):
            return
        
        view_map = {
            "Perspective": 'iso',
            "Top": 'xy',
            "Front": 'xz',
            "Right": 'yz',
            "Isometric": 'iso'
        }
        
        if mode in view_map:
            self.plotter.view_isometric() if mode == "Isometric" else self.plotter.view_xy() if mode == "Top" else \
            self.plotter.view_xz() if mode == "Front" else self.plotter.view_yz()
    
    def _on_render_mode_changed(self, mode: str) -> None:
        """Change render mode."""
        if not HAS_PYVISTA or not hasattr(self, 'plotter'):
            return
        
        if mode == "Wireframe":
            self.plotter.show_edges = True
            self.plotter.mesh_style = 'wireframe'
        elif mode == "Points":
            self.plotter.mesh_style = 'points'
        else:
            self.plotter.mesh_style = 'surface'
            self.plotter.show_edges = False
        
        self.plotter.render()
    
    def _on_pick(self, point: tuple) -> None:
        """Handle point picking."""
        # Could show entity info
        pass
    
    def _on_cell_pick(self, cell: tuple) -> None:
        """Handle cell picking."""
        # Could show entity info
        pass
    
    def _update_entity_count(self, count: int) -> None:
        """Update entity count label."""
        self.entity_count_label.setText(f"Entities: {count}")
    
    def get_selection(self) -> list[str]:
        return self._selected_entities
    
    def set_selection(self, entity_ids: list[str]) -> None:
        """Set selection from 2D view."""
        self._selected_entities = entity_ids
        self.update()
    
    def paintEvent(self, event) -> None:
        """Paint 3D view for placeholder."""
        if HAS_PYVISTA and hasattr(self, 'plotter'):
            return  # PyVista handles its own painting
        
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(26, 26, 26))
        
        painter.setPen(QColor(80, 80, 80))
        painter.setFont(QFont("Arial", 14))
        painter.drawText(self.rect(), Qt.AlignCenter, 
            "3D Viewport\n(PyVista not installed - install with: pip install pyvista pyvistaqt)")


def create_viewport_3d() -> Viewport3D:
    return Viewport3D()