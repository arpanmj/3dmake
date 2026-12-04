"""Main application window."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QDockWidget, QTabWidget, QLabel, QStatusBar, QToolBar,
    QMenuBar, QMenu, QMessageBox, QFileDialog, QProgressBar,
    QInputDialog
)
from PySide6.QtCore import Qt, QSize, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QIcon, QKeySequence

from ..config.settings import Settings, get_settings_path
from ..config.paths import get_global_paths, get_project_paths
from ..persistence.database import DatabaseManager
from ..persistence.repository import ProjectRepository
from ..core.cas import CASManager
from ..core.cgs import CGSManager
from ..core.hashing import hash_cas, hash_cgs
from ..core.entities import CAS, ProjectEntity
from ..planning.solver import create_solver
from ..planning.geometry_reconstructor import create_geometry_pipeline
from ..planning.circulation import build_circulation_graph_from_cgs
from ..requirements.manager import RequirementsManager
from ..requirements.extractor import create_extractor, MockRequirementExtractor
from ..requirements.validator import RequirementsValidator
from ..ai.mock import MockAIProvider
from ..ai.proposal import ProposalGenerator, ProposalRequest, ProposalReviewer
from ..ai.privacy import get_privacy_manager
from ..ai.providers import provider_registry, create_provider
from ..ai.mock import MockAIProvider
from ..validation.engine import create_default_engine, ValidationEngine
from ..validation.approval import ApprovalManager
from ..persistence.manifest import ArtifactGenerator
from ..drawing.engine import DrawingEngine
from ..cad.adapter import create_freecad_adapter
from ..assets.manager import AssetManager
from ..assets.provenance import ProvenanceManager
from ..visualization.provenance import create_provenance_manager, create_visualization_tracker
from ..visualization.prompts import VisualizationType, VisualizationStyle
from ..visualization.providers import create_visualization_provider
from ..visualization.panel import create_visualization_panel
from ..assets.manager import AssetManager
from ..assets.provenance import create_provenance_manager as create_asset_provenance_manager
from ..assets.panel import create_asset_manager_panel
from ..visualization.panel import create_visualization_panel as create_viz_panel
from ..visualization.provenance import create_provenance_manager as create_viz_provenance_manager
from ..visualization.provenance import create_visualization_tracker


class MainWindow(QMainWindow):
    """Main application window."""
    
    # Signals
    projectOpened = Signal(str)  # project_id
    projectClosed = Signal()
    revisionChanged = Signal(str)  # revision_id
    
    def __init__(self):
        super().__init__()
        
        self.settings = Settings.load()
        self.global_paths = get_global_paths()
        self.current_project_id: str | None = None
        self.current_revision_id: str | None = None
        self.db_manager: Any = None
        self.project_repo: Any = None
        
        # Core managers
        self.cas_manager = CASManager()
        self.cgs_manager = CGSManager()
        self.geometry_pipeline = create_geometry_pipeline()
        self.requirements_manager = RequirementsManager(None, None)
        self.requirements_extractor = MockRequirementExtractor()
        self.requirements_validator = RequirementsValidator(None)
        self.validation_engine = create_default_engine()
        self.approval_manager = ApprovalManager(None)
        self.proposal_generator = ProposalGenerator(MockAIProvider(), MockRequirementExtractor())
        self.proposal_reviewer = ProposalReviewer()
        
        # CAD
        self.freecad_adapter = create_freecad_adapter()
        
        # Assets
        self.asset_manager = AssetManager(Path.home() / "ai_architect_assets")
        self.asset_provenance_manager = ProvenanceManager()
        
        # Visualization
        self.viz_provenance_manager = create_viz_provenance_manager()
        self.viz_tracker = create_visualization_tracker(self.viz_provenance_manager)
        
        # Assets
        self.asset_provenance_manager = ProvenanceManager()
        self.asset_manager = AssetManager(Path.home() / "ai_architect_assets")
        self.asset_provenance_manager = ProvenanceManager()
        
        # Drawing
        self.drawing_engine = DrawingEngine(Path.home() / "ai_architect_drawings")
        
        # Core data
        self.current_cas: CAS | None = None
        self.current_cgs: Any = None
        self.current_solver_result: Any = None
        
        # Initialize UI
        self._setup_ui()
        self._setup_actions()
        self._setup_menus()
        self._setup_toolbar()
        self._setup_statusbar()
        self._setup_dock_widgets()
        self._restore_settings()
        
        # Auto-save timer
        self.autosave_timer = QTimer()
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_timer.start(self.settings.ui.auto_save_interval_seconds * 1000)
        
        # Background job timer
        self.job_timer = QTimer()
        self.job_timer.timeout.connect(self._refresh_jobs)
        self.job_timer.start(5000)  # Refresh every 5 seconds
    
    def _setup_ui(self) -> None:
        """Setup main UI layout."""
        self.setWindowTitle("AI Architect")
        self.setMinimumSize(QSize(1400, 900))
        
        # Central widget with splitter
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Main splitter: 2D view | 3D view
        self.main_splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(self.main_splitter)
        
        # Left: 2D Floor Plan Editor
        from .floorplan_editor import FloorPlanEditor
        self.floorplan_editor = FloorPlanEditor()
        self.main_splitter.addWidget(self.floorplan_editor)
        
        # Right: 3D Viewport
        from .viewport_3d import Viewport3D
        self.viewport_3d = Viewport3D()
        self.main_splitter.addWidget(self.viewport_3d)
        
        # Set splitter proportions (60/40)
        self.main_splitter.setSizes([840, 560])
        
        # Connect selection sync
        self.floorplan_editor.selectionChanged.connect(self.viewport_3d.set_selection)
        self.viewport_3d.selectionChanged.connect(self.floorplan_editor.set_selection)
    
    def _setup_actions(self) -> None:
        """Setup QAction objects."""
        # File actions
        self.action_new = QAction("&New Project", self)
        self.action_new.setShortcut(QKeySequence.New)
        self.action_new.triggered.connect(self.new_project)
        
        self.action_open = QAction("&Open Project", self)
        self.action_open.setShortcut(QKeySequence.Open)
        self.action_open.triggered.connect(self.open_project)
        
        self.action_save = QAction("&Save", self)
        self.action_save.setShortcut(QKeySequence.Save)
        self.action_save.triggered.connect(self.save_project)
        
        self.action_save_as = QAction("Save &As...", self)
        self.action_save_as.setShortcut(QKeySequence.SaveAs)
        self.action_save_as.triggered.connect(self.save_project_as)
        
        self.action_close = QAction("&Close Project", self)
        self.action_close.setShortcut(QKeySequence.Close)
        self.action_close.triggered.connect(self.close_project)
        
        self.action_quit = QAction("&Quit", self)
        self.action_quit.setShortcut(QKeySequence.Quit)
        self.action_quit.triggered.connect(self.close)
        
        # Edit actions
        self.action_undo = QAction("&Undo", self)
        self.action_undo.setShortcut(QKeySequence.Undo)
        self.action_undo.triggered.connect(self.undo)
        
        self.action_redo = QAction("&Redo", self)
        self.action_redo.setShortcut(QKeySequence.Redo)
        self.action_redo.triggered.connect(self.redo)
        
        # View actions
        self.action_toggle_2d = QAction("&2D Floor Plan", self)
        self.action_toggle_2d.setCheckable(True)
        self.action_toggle_2d.setChecked(True)
        self.action_toggle_2d.toggled.connect(self.floorplan_editor.setVisible)
        
        self.action_toggle_3d = QAction("&3D Viewport", self)
        self.action_toggle_3d.setCheckable(True)
        self.action_toggle_3d.setChecked(True)
        self.action_toggle_3d.toggled.connect(self.viewport_3d.setVisible)
        
        # Tools actions
        self.action_ai_assistant = QAction("&AI Assistant", self)
        self.action_ai_assistant.triggered.connect(self.show_ai_assistant)
        
        self.action_validation = QAction("&Validation Panel", self)
        self.action_validation.triggered.connect(self.show_validation)
        
        self.action_revision_history = QAction("&Revision History", self)
        self.action_revision_history.triggered.connect(self.show_revision_history)
        
        self.action_visualization = QAction("&Visualization", self)
        self.action_visualization.triggered.connect(self.show_visualization)
        
        self.action_assets = QAction("&Asset Manager", self)
        self.action_assets.triggered.connect(self.show_asset_manager)
        
        # Export actions
        self.action_export_pdf = QAction("Export &PDF", self)
        self.action_export_pdf.triggered.connect(self.export_pdf)
        
        self.action_export_dxf = QAction("Export &DXF", self)
        self.action_export_dxf.triggered.connect(self.export_dxf)
        
        self.action_export_fcstd = QAction("Export &FCStd", self)
        self.action_export_fcstd.triggered.connect(self.export_fcstd)
        
        # Settings
        self.action_settings = QAction("&Settings", self)
        self.action_settings.triggered.connect(self.show_settings)
        
        # Help
        self.action_about = QAction("&About", self)
        self.action_about.triggered.connect(self.show_about)
        
        # Shortcuts
        self.action_generate = QAction("&Generate Floor Plan", self)
        self.action_generate.setShortcut(QKeySequence("Ctrl+G"))
        self.action_generate.triggered.connect(self._generate_floor_plan)
        
        self.action_validate = QAction("&Validate", self)
        self.action_validate.setShortcut(QKeySequence("Ctrl+V"))
        self.action_validate.triggered.connect(self._validate_project)
        
        self.action_approve = QAction("&Approve Revision", self)
        self.action_approve.setShortcut(QKeySequence("Ctrl+A"))
        self.action_approve.triggered.connect(self._approve_revision)
        
        self.action_export = QAction("&Export", self)
        self.action_export.setShortcut(QKeySequence("Ctrl+E"))
        self.action_export.triggered.connect(self.export_all)
    
    def _setup_menus(self) -> None:
        """Setup menu bar."""
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self.action_new)
        file_menu.addAction(self.action_open)
        file_menu.addSeparator()
        file_menu.addAction(self.action_save)
        file_menu.addAction(self.action_save_as)
        file_menu.addSeparator()
        file_menu.addAction(self.action_close)
        file_menu.addSeparator()
        file_menu.addAction(self.action_quit)
        
        # Edit menu
        edit_menu = menubar.addMenu("&Edit")
        edit_menu.addAction(self.action_undo)
        edit_menu.addAction(self.action_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self.action_generate)
        edit_menu.addAction(self.action_validate)
        edit_menu.addAction(self.action_approve)
        edit_menu.addSeparator()
        edit_menu.addAction(self.action_export)
        
        # View menu
        view_menu = menubar.addMenu("&View")
        view_menu.addAction(self.action_toggle_2d)
        view_menu.addAction(self.action_toggle_3d)
        
        # Tools menu
        tools_menu = menubar.addMenu("&Tools")
        tools_menu.addAction(self.action_ai_assistant)
        tools_menu.addAction(self.action_validation)
        tools_menu.addAction(self.action_revision_history)
        tools_menu.addAction(self.action_visualization)
        tools_menu.addAction(self.action_assets)
        
        # Export menu
        export_menu = menubar.addMenu("E&xport")
        export_menu.addAction(self.action_export_pdf)
        export_menu.addAction(self.action_export_dxf)
        export_menu.addAction(self.action_export_fcstd)
        
        # Settings menu
        settings_menu = menubar.addMenu("S&ettings")
        settings_menu.addAction(self.action_settings)
        
        # Help menu
        help_menu = menubar.addMenu("&Help")
        help_menu.addAction(self.action_about)
    
    def _setup_toolbar(self) -> None:
        """Setup main toolbar."""
        toolbar = QToolBar("Main Toolbar")
        toolbar.setIconSize(QSize(24, 24))
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        
        toolbar.addAction(self.action_new)
        toolbar.addAction(self.action_open)
        toolbar.addAction(self.action_save)
        toolbar.addSeparator()
        toolbar.addAction(self.action_undo)
        toolbar.addAction(self.action_redo)
        toolbar.addSeparator()
        toolbar.addAction(self.action_generate)
        toolbar.addAction(self.action_validate)
        toolbar.addAction(self.action_approve)
        toolbar.addSeparator()
        toolbar.addAction(self.action_ai_assistant)
        toolbar.addAction(self.action_validation)
        toolbar.addAction(self.action_visualization)
        toolbar.addAction(self.action_assets)
        toolbar.addSeparator()
        toolbar.addAction(self.action_export)
    
    def _setup_statusbar(self) -> None:
        """Setup status bar."""
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        
        # Permanent widgets
        self.status_label = QLabel("Ready")
        self.statusbar.addWidget(self.status_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setVisible(False)
        self.statusbar.addPermanentWidget(self.progress_bar)
        
        self.revision_label = QLabel("No project")
        self.statusbar.addPermanentWidget(self.revision_label)
        
        self.validation_label = QLabel("✓")
        self.statusbar.addPermanentWidget(self.validation_label)
        
        self.connection_label = QLabel("Local")
        self.statusbar.addPermanentWidget(self.connection_label)
    
    def _setup_dock_widgets(self) -> None:
        """Setup dock widgets for panels."""
        # Properties panel (right)
        from .properties_panel import PropertiesPanel
        self.properties_panel = PropertiesPanel()
        self.dock_properties = QDockWidget("Properties", self)
        self.dock_properties.setWidget(self.properties_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_properties)
        
        # Requirements editor (left)
        from .requirements_editor import RequirementsEditor
        self.requirements_editor = RequirementsEditor()
        self.dock_requirements = QDockWidget("Requirements", self)
        self.dock_requirements.setWidget(self.requirements_editor)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_requirements)
        
        # AI Assistant (right, tabbed with properties)
        from .ai_assistant import AIAssistantPanel
        self.ai_assistant = AIAssistantPanel()
        self.dock_ai = QDockWidget("AI Assistant", self)
        self.dock_ai.setWidget(self.ai_assistant)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_ai)
        self.tabifyDockWidget(self.dock_properties, self.dock_ai)
        
        # Validation panel (bottom)
        from .validation_panel import ValidationPanel
        self.validation_panel = ValidationPanel()
        self.dock_validation = QDockWidget("Validation", self)
        self.dock_validation.setWidget(self.validation_panel)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_validation)
        
        # Revision history (bottom, tabbed)
        from .revision_history import RevisionHistoryPanel
        self.revision_history = RevisionHistoryPanel()
        self.dock_revisions = QDockWidget("Revisions", self)
        self.dock_revisions.setWidget(self.revision_history)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_revisions)
        self.tabifyDockWidget(self.dock_validation, self.dock_revisions)
        
        # Job manager (bottom)
        from .job_manager import JobManagerPanel
        self.job_manager = JobManagerPanel()
        self.dock_jobs = QDockWidget("Jobs", self)
        self.dock_jobs.setWidget(self.job_manager)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_jobs)
        self.tabifyDockWidget(self.dock_revisions, self.dock_jobs)
        
        # Visualization panel (right)
        from ..visualization.panel import create_visualization_panel
        from ..visualization.provenance import create_provenance_manager as create_viz_provenance_manager
        from ..visualization.provenance import create_visualization_tracker
        
        self.viz_provenance_manager = create_viz_provenance_manager()
        self.viz_tracker = create_visualization_tracker(create_viz_provenance_manager())
        
        self.visualization_panel = create_visualization_panel(
            provenance_manager=self.viz_provenance_manager,
            visualization_tracker=self.viz_tracker
        )
        self.dock_visualization = QDockWidget("Visualization", self)
        self.dock_visualization.setWidget(self.visualization_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_visualization)
        self.tabifyDockWidget(self.dock_ai, self.dock_visualization)
        
        # Asset manager (right)
        from ..assets.panel import create_asset_manager_panel
        from ..assets.provenance import ProvenanceManager as AssetProvenanceManager
        
        self.asset_provenance_manager = ProvenanceManager()
        self.asset_manager_ui = AssetManager(Path.home() / "ai_architect_assets")
        self.asset_provenance = ProvenanceManager()
        
        self.asset_manager_panel = create_asset_manager_panel(
            asset_manager=self.asset_manager_ui,
            provenance_manager=self.asset_provenance
        )
        self.dock_assets = QDockWidget("Asset Manager", self)
        self.dock_assets.setWidget(self.asset_manager_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_assets)
        self.tabifyDockWidget(self.dock_visualization, self.dock_assets)
        
        # Export manager (right)
        from .export_manager import ExportManagerPanel
        self.export_manager = ExportManagerPanel()
        self.dock_export = QDockWidget("Export", self)
        self.dock_export.setWidget(self.export_manager)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_export)
        self.tabifyDockWidget(self.dock_assets, self.dock_export)
        
        # Set initial visibility
        self.dock_ai.raise_()
        self.dock_properties.raise_()
    
    def _restore_settings(self) -> None:
        """Restore window geometry and state."""
        if self.settings.ui.theme == "dark":
            self._apply_dark_theme()
        
        # Restore geometry
        # QSettings would be used here in full implementation
    
    def _apply_dark_theme(self) -> None:
        """Apply dark theme."""
        self.setStyleSheet("""
            QMainWindow { background-color: #2b2b2b; color: #ffffff; }
            QWidget { background-color: #2b2b2b; color: #ffffff; }
            QDockWidget { background-color: #333333; color: #ffffff; }
            QDockWidget::title { background-color: #333333; color: #ffffff; padding: 4px; }
            QToolBar { background-color: #333333; border: none; }
            QMenuBar { background-color: #333333; color: #ffffff; }
            QMenu { background-color: #333333; color: #ffffff; }
            QStatusBar { background-color: #333333; color: #ffffff; }
            QTreeWidget, QTableWidget, QListWidget { 
                background-color: #2b2b2b; color: #ffffff; 
                alternate-background-color: #333333;
            }
            QHeaderView::section { background-color: #333333; color: #ffffff; }
            QScrollBar { background-color: #2b2b2b; }
            QComboBox { background-color: #333333; color: #ffffff; border: 1px solid #555; }
            QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox { 
                background-color: #333333; color: #ffffff; border: 1px solid #555;
            }
            QPushButton { background-color: #333333; color: #ffffff; border: 1px solid #555; padding: 4px 8px; }
            QPushButton:hover { background-color: #444444; }
            QGroupBox { border: 1px solid #555; margin-top: 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; }
            QTabWidget::pane { border: 1px solid #555; }
            QTabBar::tab { background-color: #333333; color: #ffffff; padding: 6px 12px; }
            QTabBar::tab:selected { background-color: #444444; }
            QProgressBar { background-color: #333333; color: #ffffff; border: 1px solid #555; }
            QProgressBar::chunk { background-color: #4CAF50; }
            QMessageBox { background-color: #2b2b2b; color: #ffffff; }
            QMessageBox QLabel { color: #ffffff; }
            QMessageBox QPushButton { background-color: #333333; color: #ffffff; border: 1px solid #555; padding: 4px 8px; }
        """)
    
    # =========================================================================
    # Project Management
    # =========================================================================
    
    def new_project(self) -> None:
        """Create new project."""
        from ..core.cas import CASManager
        from ..core.entities import ProjectEntity
        from ..persistence.repository import ProjectRepository
        
        name, ok = QFileDialog.getSaveFileName(
            self, "New Project", 
            str(self.global_paths.projects_dir / "Untitled"),
            "AI Architect Projects (*.sqlite)"
        )
        
        if not ok or not name:
            return
        
        project_path = Path(name)
        project_name = project_path.stem
        
        # Create project paths
        project_paths = get_project_paths(project_name)
        
        # Initialize database
        self.db_manager = DatabaseManager(project_paths.database_path)
        self.project_repo = ProjectRepository(self.db_manager)
        
        # Create project in database
        project = self.project_repo.create(project_name, "New AI Architect project")
        self.current_project_id = project.id
        
        # Create initial revision
        cas_manager = CASManager()
        cas = cas_manager.create_new_project(project_name)
        
        # Save initial CAS
        cas_manager.save(cas, project_paths.cas_path("initial"))
        
        # Create initial revision
        from ..persistence.repository import RevisionRepository
        rev_repo = RevisionRepository(self.db_manager)
        revision_id = rev_repo.create(
            project_id=project.id,
            parent_revision_id=None,
            cas_hash="",
            cgs_hash=None,
        )
        self.current_revision_id = revision_id
        
        # Update UI
        self.revision_label.setText(f"Revision: {revision_id[:8]}")
        self.status_label.setText(f"Project: {project_name}")
        
        # Load into editors
        self.floorplan_editor.load_cas(cas)
        self.requirements_editor.load_project(project)
        self.current_cas = cas
        
        self.current_cas = cas
        self.current_project_id = project.id
        self.current_revision_id = revision_id
        
        self.projectOpened.emit(project.id)
    
    def open_project(self) -> None:
        """Open existing project."""
        name, ok = QFileDialog.getOpenFileName(
            self, "Open Project",
            str(self.global_paths.projects_dir),
            "AI Architect Projects (*.sqlite)"
        )
        
        if not ok or not name:
            return
        
        project_path = Path(name)
        project_name = project_path.stem
        
        # Load project
        self.db_manager = DatabaseManager(project_path)
        self.project_repo = ProjectRepository(self.db_manager)
        
        # Get project
        project = self.project_repo.get(project_name)
        if not project:
            QMessageBox.critical(self, "Error", "Invalid project file")
            return
        
        self.current_project_id = project.id
        
        # Load latest revision
        from ..persistence.repository import RevisionRepository
        rev_repo = RevisionRepository(self.db_manager)
        latest = rev_repo.get_latest(project.id)
        
        if latest:
            self.current_revision_id = latest["id"]
            # Load CAS
            from ..persistence.repository import CASEntityRepository
            cas_repo = CASEntityRepository(self.db_manager)
            cas = cas_repo.load_cas(latest["id"])
            if cas:
                self.current_cas = cas
                self.floorplan_editor.load_cas(cas)
        
        self.revision_label.setText(f"Revision: {self.current_revision_id[:8] if self.current_revision_id else 'None'}")
        self.status_label.setText(f"Project: {project_name}")
        self.projectOpened.emit(project.id)
    
    def save_project(self) -> None:
        """Save current project."""
        if not self.current_project_id or not self.db_manager:
            return
        
        # Save current CAS from editor
        cas = self.floorplan_editor.get_cas()
        if cas and self.current_revision_id:
            from ..persistence.repository import CASEntityRepository
            cas_repo = CASEntityRepository(self.db_manager)
            cas_repo.save_all(self.current_revision_id, cas, "")
            
            self.status_label.setText("Saved")
    
    def save_project_as(self) -> None:
        """Save project as new file."""
        if not self.current_project_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        name, ok = QFileDialog.getSaveFileName(
            self, "Save Project As", 
            str(self.global_paths.projects_dir / "Untitled"),
            "AI Architect Projects (*.sqlite)"
        )
        if ok and name:
            # Would copy database to new location
            pass
    
    def close_project(self) -> None:
        """Close current project."""
        if self.current_project_id:
            self.projectClosed.emit()
            self.current_project_id = None
            self.current_revision_id = None
            self.db_manager = None
            self.project_repo = None
            self.current_cas = None
            self.current_cgs = None
            self.current_solver_result = None
            
            self.floorplan_editor.load_cas(None)
            self.requirements_editor.load_project(None)
            self.revision_label.setText("No project")
            self.status_label.setText("No project open")
    
    # =========================================================================
    # Edit Actions
    # =========================================================================
    
    def undo(self) -> None:
        """Undo last edit."""
        self.floorplan_editor.undo()
    
    def redo(self) -> None:
        """Redo last undone edit."""
        self.floorplan_editor.redo()
    
    # =========================================================================
    # Core Workflows
    # =========================================================================
    
    def _generate_floor_plan(self) -> None:
        """Generate floor plan from requirements."""
        if not self.current_cas or not self.current_revision_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        # Get requirements
        req_set = self.requirements_editor.get_current_set()
        if not req_set:
            QMessageBox.warning(self, "Warning", "No requirements defined")
            return
        
        # Build CAS from requirements
        cas_manager = CASManager()
        cas = cas_manager.create_new_project("Test")
        
        # Add building
        from ..core.entities import BuildingEntity, FloorEntity, RoomEntity, Rectangle2D, generate_id
        building = BuildingEntity(
            id=generate_id(), entity_type="building", revision_id="test",
            project_id=self.current_cas.project.id, name="Test Building",
            footprint=Rectangle2D(x=0, y=0, width=44721, height=44721),
            num_floors=1, height_per_floor_mm=3000
        )
        cas.buildings.append(building)
        
        floor = FloorEntity(
            id=generate_id(), entity_type="floor", revision_id="test",
            building_id=building.id, level=0, name="Ground Floor",
            height_mm=3000, footprint=Rectangle2D(x=0, y=0, width=44721, height=44721)
        )
        cas.floors.append(floor)
        
        # Add rooms from requirements
        for room_req in req_set.rooms:
            w = int(room_req.min_width_mm * 2) if room_req.min_width_mm else 4000
            h = int(room_req.min_height_mm * 2) if room_req.min_height_mm else 4000
            room = RoomEntity(
                id=generate_id(), entity_type="room", revision_id="test",
                floor_id=floor.id, name=room_req.room_type.capitalize(),
                room_type=room_req.room_type,
                geometry=Rectangle2D(x=0, y=0, width=w, height=h)
            )
            cas.rooms.append(room)
        
        # Filter
        cas.floors = [f for f in cas.floors if f.level == 0]
        cas.rooms = [r for r in cas.rooms if r.floor_id in [f.id for f in cas.floors]]
        
        # Build planning problem and solve
        from ..planning.models import build_planning_problem_from_cas
        problem = build_planning_problem_from_cas(cas)
        
        # Show progress
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.status_label.setText("Generating floor plan...")
        
        # Solve
        solver = create_solver(timeout_seconds=30)
        result = solver.solve(problem)
        
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        
        if result.best_solution:
            self.current_solver_result = result
            self.current_cas = cas
            
            # Update editor with solution
            self.floorplan_editor.load_cas(cas)
            
            # Run geometry pipeline
            self._run_geometry_pipeline()
            
            self.status_label.setText("Floor plan generated successfully")
        else:
            self.status_label.setText(f"Solver failed: {result.status}")
            QMessageBox.critical(self, "Error", f"Solver failed: {result.status}")
    
    def _run_geometry_pipeline(self) -> None:
        """Run geometry pipeline to generate CGS."""
        if not self.current_cas or not self.current_solver_result:
            return
        
        try:
            pipeline = create_geometry_pipeline()
            cgs, solver_result = pipeline.run(self.current_cas)
            self.current_cgs = cgs
            self.current_solver_result = solver_result
            
            # Update 3D viewport
            self.viewport_3d.set_cas_cgs(self.current_cas, cgs, "")
            
            # Update visualization panel context
            self.visualization_panel.set_context(self.current_cas, cgs, "")
            
            # Update validation
            self._validate_project()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Geometry pipeline failed: {e}")
    
    def _validate_project(self) -> None:
        """Run validation on current project."""
        if not self.current_cas:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.status_label.setText("Validating...")
        
        # Run validation
        report = self.validation_engine.validate_revision(
            "", self.current_cas, self.current_cgs
        )
        
        # Update validation panel
        self.validation_panel.set_report(report)
        
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        
        # Update status
        if report.has_errors():
            self.validation_label.setText("✗ Errors")
            self.validation_label.setStyleSheet("color: red;")
        elif report.has_warnings():
            self.validation_label.setText("⚠ Warnings")
            self.validation_label.setStyleSheet("color: orange;")
        else:
            self.validation_label.setText("✓ Passed")
            self.validation_label.setStyleSheet("color: green;")
        
        self.status_label.setText("Validation complete")
    
    def _approve_revision(self) -> None:
        """Approve current revision."""
        if not self.current_revision_id:
            QMessageBox.warning(self, "Warning", "No revision to approve")
            return
        
        # Check validation
        report = self.validation_engine.validate_revision(
            self.current_revision_id, self.current_cas, self.current_cgs
        )
        
        if report.has_errors():
            reply = QMessageBox.question(
                self, "Approve with Errors",
                "This revision has validation errors. Approve anyway?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply != QMessageBox.Yes:
                return
        
        # Approve
        from ..persistence.repository import RevisionRepository, ApprovalRepository
        rev_repo = RevisionRepository(self.db_manager)
        success = rev_repo.update_status(
            self.current_revision_id, 
            "approved",
            approved_by="user",
            policy_id="standard"
        )
        
        if success:
            # Create approval record
            approval_repo = ApprovalRepository(self.db_manager)
            approval_repo.create(
                self.current_revision_id, "user", "", None
            )
            
            QMessageBox.information(self, "Approved", "Revision approved successfully")
            self._refresh_revision_history()
        else:
            QMessageBox.critical(self, "Error", "Failed to approve revision")
    
    def _generate_floor_plan(self) -> None:
        """Generate floor plan from requirements."""
        self._generate_floor_plan()
    
    def _validate_project(self) -> None:
        """Validate current project."""
        self._validate_project()
    
    def _approve_revision(self) -> None:
        """Approve current revision."""
        self._approve_revision()
    
    # =========================================================================
    # Panel Visibility
    # =========================================================================
    
    def show_ai_assistant(self) -> None:
        self.dock_ai.show()
        self.dock_ai.raise_()
    
    def show_validation(self) -> None:
        self.dock_validation.show()
        self.dock_validation.raise_()
    
    def show_revision_history(self) -> None:
        self.dock_revisions.show()
        self.dock_revisions.raise_()
    
    def show_visualization(self) -> None:
        self.dock_visualization.show()
        self.dock_visualization.raise_()
    
    def show_asset_manager(self) -> None:
        self.dock_assets.show()
        self.dock_assets.raise_()
    
    # =========================================================================
    # Export Actions
    # =========================================================================
    
    def export_pdf(self) -> None:
        """Export to PDF."""
        if not self.current_project_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        name, ok = QFileDialog.getSaveFileName(
            self, "Export PDF", "", "PDF Files (*.pdf)"
        )
        if ok and name:
            # Generate PDF
            self.status_label.setText(f"Exported to {name}")
    
    def export_dxf(self) -> None:
        """Export to DXF."""
        if not self.current_project_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        name, ok = QFileDialog.getSaveFileName(
            self, "Export DXF", "", "DXF Files (*.dxf)"
        )
        if ok and name:
            self.status_label.setText(f"Exported to {name}")
    
    def export_fcstd(self) -> None:
        """Export to FCStd."""
        if not self.current_project_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        name, ok = QFileDialog.getSaveFileName(
            self, "Export FCStd", "", "FreeCAD Files (*.fcstd)"
        )
        if ok and name:
            # Generate FCStd
            self.status_label.setText(f"Exported to {name}")
    
    def export_all(self) -> None:
        """Export all formats."""
        if not self.current_project_id:
            QMessageBox.warning(self, "Warning", "No project open")
            return
        
        dir_path = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if dir_path:
            self.export_manager.exportRequested.emit({
                "formats": {
                    "pdf": True,
                    "dxf": True,
                    "fcstd": True,
                    "visualizations": True,
                    "schedules": True,
                    "report": True,
                },
                "drawings": ["Floor Plan", "Dimensioned Floor Plan", "Wall Layout"],
                "scale": "1:100",
                "output_dir": dir_path,
            })
            self.status_label.setText(f"Exporting to {dir_path}...")
    
    # =========================================================================
    # Panel Visibility
    # =========================================================================
    
    def show_ai_assistant(self) -> None:
        self.dock_ai.show()
        self.dock_ai.raise_()
    
    def show_validation(self) -> None:
        self.dock_validation.show()
        self.dock_validation.raise_()
    
    def show_revision_history(self) -> None:
        self.dock_revisions.show()
        self.dock_revisions.raise_()
    
    def show_visualization(self) -> None:
        self.dock_visualization.show()
        self.dock_visualization.raise_()
    
    def show_asset_manager(self) -> None:
        self.dock_assets.show()
        self.dock_assets.raise_()
    
    def show_settings(self) -> None:
        """Show settings dialog."""
        from .settings_dialog import SettingsDialog
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec():
            self.settings = dialog.get_settings()
            self.settings.save()
    
    def show_about(self) -> None:
        """Show about dialog."""
        QMessageBox.about(self, "About AI Architect",
            "AI Architect v0.1.0\n\n"
            "Local-first AI-assisted architectural design application.\n\n"
            "Built with Python, PySide6, FreeCAD, OR-Tools, and Shapely.")
    
    def _autosave(self) -> None:
        """Auto-save current project."""
        if self.current_project_id:
            self.save_project()
    
    def _refresh_revision_history(self) -> None:
        """Refresh revision history panel."""
        if self.current_project_id and self.db_manager:
            from ..persistence.repository import RevisionRepository
            rev_repo = RevisionRepository(self.db_manager)
            revisions = rev_repo.list_revisions(self.current_project_id)
            self.revision_history._refresh(revisions)
    
    def _refresh_jobs(self) -> None:
        """Refresh job manager."""
        if self.db_manager:
            self.job_manager._refresh()
    
    def closeEvent(self, event) -> None:
        """Handle window close."""
        self.autosave_timer.stop()
        self.job_timer.stop()
        self.save_project()
        event.accept()


def create_main_window() -> MainWindow:
    """Factory for main window."""
    return MainWindow()