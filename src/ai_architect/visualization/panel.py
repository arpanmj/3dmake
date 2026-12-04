"""Visualization Panel for the UI."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QProgressBar, QListWidget, QListWidgetItem,
    QSplitter, QTextEdit, QGroupBox, QFormLayout, QCheckBox,
    QSpinBox, QDoubleSpinBox, QLineEdit, QTabWidget, QWidget,
    QScrollArea, QVBoxLayout, QMessageBox, QFileDialog
)
from PySide6.QtCore import Qt, Signal, Slot, QThread, QObject

from ..ai.mock import MockVisionProvider, Mock3DProvider
from ..visualization.providers import VisualizationProviderRegistry, create_visualization_provider
from ..visualization.prompts import (VisualizationPrompt, VisualizationType, VisualizationStyle,
                                      build_exterior_prompt, build_interior_prompt, build_concept_prompt,
                                      build_material_board_prompt, generate_view_list)
from ..visualization.provenance import create_provenance_manager, create_visualization_tracker
from ..core.hashing import hash_cas, hash_cgs
from ..core.entities import CAS, CGS


class VisualizationWorker(QObject):
    """Worker for visualization generation."""
    
    finished = Signal(str, bool, str, object)  # visualization_id, success, error, metadata
    progress = Signal(int)
    status_update = Signal(str)
    
    def __init__(self, provider: Any, prompt: VisualizationPrompt, output_path: Path):
        super().__init__()
        self.provider = provider
        self.prompt = prompt
        self.output_path = output_path
    
    def run(self) -> None:
        try:
            self.progress.emit(10)
            self.status_update.emit("Generating visualization...")
            
            result = self.provider.generate(self.prompt, self.output_path)
            
            self.progress.emit(100)
            self.finished.emit(
                self.prompt.prompt_id,
                result.success,
                result.error or "",
                {"image_path": str(result.image_path) if result.image_path else None,
                 "image_url": result.image_url,
                 "metadata": result.metadata}
            )
        except Exception as e:
            self.finished.emit("", False, str(e), {})


class VisualizationPanel(QWidget):
    """Visualization panel for the UI."""
    
    visualizationGenerated = Signal(str, dict)  # visualization_id, metadata
    visualizationRequested = Signal(VisualizationPrompt)
    
    def __init__(self, provenance_manager: Any = None, visualization_tracker: Any = None):
        super().__init__()
        
        self.provenance_manager = provenance_manager or create_provenance_manager()
        self.visualization_tracker = visualization_tracker
        
        self.provider_registry = VisualizationProviderRegistry()
        self._register_default_providers()
        
        self.current_cas: Any = None
        self.current_cgs: Any = None
        self.current_revision_id: str = ""
        
        self._setup_ui()
        self._connect_signals()
    
    def _register_default_providers(self) -> None:
        """Register default visualization providers."""
        # Register mock providers for offline development
        self.provider_registry.register(MockVisionProvider())
        self.provider_registry.register(Mock3DProvider())
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Provider selection
        provider_group = QGroupBox("Visualization Provider")
        provider_layout = QFormLayout(provider_group)
        layout.addWidget(provider_group)
        
        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["Mock (Offline)", "FLUX", "Stable Diffusion", "TRELLIS"])
        self.provider_combo.currentTextChanged.connect(self._on_provider_changed)
        provider_layout.addRow("Provider:", self.provider_combo)
        
        # Visualization type
        type_group = QGroupBox("Visualization Type")
        type_layout = QVBoxLayout(type_group)
        layout.addWidget(type_group)
        
        self.type_combo = QComboBox()
        self.type_combo.addItems([
            "Exterior", "Interior", "Aerial", "Section", 
            "Axonometric", "Render", "Concept", "Material Board"
        ])
        type_layout.addWidget(self.type_combo)
        
        # Style
        style_group = QGroupBox("Style")
        style_layout = QFormLayout(style_group)
        layout.addWidget(style_group)
        
        self.style_combo = QComboBox()
        self.style_combo.addItems([
            "Photorealistic", "Sketch", "Watercolor", 
            "Blueprint", "Isometric", "Minimalist", "Artistic"
        ])
        style_layout.addRow("Style:", self.style_combo)
        
        # Parameters
        params_group = QGroupBox("Parameters")
        params_layout = QFormLayout(params_group)
        layout.addWidget(params_group)
        
        self.time_combo = QComboBox()
        self.time_combo.addItems(["Day", "Dawn", "Dusk", "Night"])
        params_layout.addRow("Time of Day:", self.time_combo)
        
        self.season_combo = QComboBox()
        self.season_combo.addItems(["Spring", "Summer", "Autumn", "Winter"])
        params_layout.addRow("Season:", self.season_combo)
        
        self.weather_combo = QComboBox()
        self.weather_combo.addItems(["Clear", "Cloudy", "Rain", "Fog"])
        params_layout.addRow("Weather:", self.weather_combo)
        
        # Quick actions
        quick_group = QGroupBox("Quick Actions")
        quick_layout = QVBoxLayout(quick_group)
        layout.addWidget(quick_group)
        
        btn_layout = QHBoxLayout()
        quick_layout.addLayout(btn_layout)
        
        self.btn_exterior = QPushButton("Generate Exterior")
        self.btn_exterior.clicked.connect(self._generate_exterior)
        btn_layout.addWidget(self.btn_exterior)
        
        self.btn_interior = QPushButton("Generate Interior")
        self.btn_interior.clicked.connect(self._generate_interior)
        btn_layout.addWidget(self.btn_interior)
        
        self.btn_concept = QPushButton("Generate Concept")
        self.btn_concept.clicked.connect(self._generate_concept)
        btn_layout.addWidget(self.btn_concept)
        
        self.btn_material = QPushButton("Material Board")
        self.btn_material.clicked.connect(self._generate_material_board)
        btn_layout.addWidget(self.btn_material)
        
        # Progress
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        
        # Results
        results_group = QGroupBox("Generated Visualizations")
        results_layout = QVBoxLayout(results_group)
        layout.addWidget(results_group)
        
        self.results_list = QListWidget()
        self.results_list.itemDoubleClicked.connect(self._on_result_double_clicked)
        layout.addWidget(self.results_list)
        
        # Status
        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)
    
    def _connect_signals(self) -> None:
        pass
    
    def set_context(self, cas: Any, cgs: Any, revision_id: str) -> None:
        """Set the current CAS/CGS context."""
        self.current_cas = cas
        self.current_cgs = cgs
        self.current_revision_id = revision_id
    
    def _on_provider_changed(self, name: str) -> None:
        """Handle provider change."""
        self.provider = self.provider_registry.get(name.lower().replace(" ", "_"))
    
    def _generate_exterior(self) -> None:
        if not self.current_cas or not self.current_cgs:
            QMessageBox.warning(self, "Warning", "No CAS/CGS loaded")
            return
        
        prompt = build_exterior_prompt(
            self.current_cas, self.current_cgs,
            VisualizationStyle(self.style_combo.currentText().lower()),
            self.time_combo.currentText().lower(),
            self.season_combo.currentText().lower(),
            self.weather_combo.currentText().lower()
        )
        
        self._generate_visualization(prompt)
    
    def _generate_interior(self) -> None:
        if not self.current_cas or not self.current_cgs:
            QMessageBox.warning(self, "Warning", "No CAS/CGS loaded")
            return
        
        # For interior, we'd need to select a room
        # For now, use first non-circulation room
        rooms = [r for r in self.current_cas.rooms if not r.is_circulation]
        if not rooms:
            QMessageBox.warning(self, "Warning", "No rooms available")
            return
        
        room = rooms[0]
        prompt = build_interior_prompt(
            self.current_cas, room.id,
            VisualizationStyle(self.style_combo.currentText().lower()),
            self.time_combo.currentText().lower(),
            "natural"
        )
        
        self._generate_visualization(prompt)
    
    def _generate_concept(self) -> None:
        if not self.current_cas:
            QMessageBox.warning(self, "Warning", "No CAS loaded")
            return
        
        prompt = build_concept_prompt(
            self.current_cas, 
            "Modern sustainable residential design with passive solar principles",
            VisualizationStyle(self.style_combo.currentText().lower())
        )
        
        self._generate_visualization(prompt)
    
    def _generate_material_board(self) -> None:
        if not self.current_cas:
            QMessageBox.warning(self, "Warning", "No CAS loaded")
            return
        
        prompt = build_material_board_prompt(self.current_cas)
        self._generate_visualization(prompt)
    
    def _generate_visualization(self, prompt: VisualizationPrompt) -> None:
        if not hasattr(self, 'provider') or self.provider is None:
            # Use mock provider
            from ..ai.mock import MockVisionProvider
            provider = MockVisionProvider()
        else:
            provider = self.provider
        
        # Create output path
        output_dir = Path.home() / "ai_architect_visualizations"
        output_dir.mkdir(exist_ok=True)
        output_path = output_dir / f"{prompt.prompt_id}.png"
        
        # Track provenance
        if self.visualization_tracker:
            prov = self.visualization_tracker.track_generation(
                self.current_revision_id,
                prompt,
                None,  # result will be filled after
                self.provider.provider_name if hasattr(self, 'provider') and self.provider else "mock",
                self.provider.model_name if hasattr(self, 'provider') and self.provider else "mock-v1",
                hash_cas(self.current_cas) if self.current_cas else "",
                hash_cgs(self.current_cgs) if self.current_cgs else ""
            )
        
        # Run generation in thread
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.status_label.setText("Generating...")
        
        self.worker = VisualizationWorker(provider, prompt, Path.cwd() / f"{prompt.prompt_id}.png")
        self.worker.finished.connect(self._on_visualization_finished)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.status_update.connect(self.status_label.setText)
        
        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()
    
    def _on_visualization_finished(self, viz_id: str, success: bool, error: str, metadata: dict) -> None:
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        
        if success:
            self.status_label.setText("Visualization generated successfully")
            
            # Add to results list
            item = QListWidgetItem(f"Visualization: {viz_id[:8]}")
            item.setData(Qt.UserRole, {"viz_id": viz_id, "metadata": metadata})
            self.results_list.addItem(item)
            
            # Update provenance
            if self.visualization_tracker:
                prov = self.visualization_tracker.get_provenance(viz_id)
                if prov:
                    prov.result = type('obj', (object,), {'result_id': viz_id, 'image_path': metadata.get('image_path'), 'success': True})()
                    self.visualization_tracker.update_approval(viz_id, "pending")
            
            self.visualizationGenerated.emit(viz_id, metadata)
        else:
            self.status_label.setText(f"Generation failed: {error}")
            QMessageBox.critical(self, "Error", f"Visualization failed: {error}")
    
    def _on_result_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole)
        if data:
            # Could open in viewer
            pass


def create_visualization_panel(provenance_manager: Any = None, visualization_tracker: Any = None) -> VisualizationPanel:
    return VisualizationPanel(provenance_manager, visualization_tracker)