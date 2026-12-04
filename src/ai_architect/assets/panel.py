"""3D Asset Management Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QProgressBar, QListWidget, QListWidgetItem,
    QSplitter, QTextEdit, QGroupBox, QFormLayout, QCheckBox,
    QSpinBox, QDoubleSpinBox, QLineEdit, QTabWidget, QWidget,
    QScrollArea, QVBoxLayout, QMessageBox, QFileDialog, QTreeWidget,
    QTreeWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView,
    QSplitter, QAbstractItemView, QMenu
)
from PySide6.QtCore import Qt, Signal, Slot, QThread, QObject, QTimer
from PySide6.QtGui import QIcon, QColor

from ..assets.manager import AssetManager, AssetMetadata, AssetInstance, AssetStatus, AssetFormat
from ..assets.validator import validate_asset
from ..assets.provenance import AssetProvenance, ProvenanceManager, AssetRegistry, COMMON_LICENSES, LicenseInfo
from ..core.entities import Point2D, Rectangle2D, CAS
from ..core.hashing import compute_file_hash
from ..config.constants import PRECISION_UNIT_MM
from ..core.geometry import Rectangle2D as CoreRectangle2D, Point2D as CorePoint2D


class AssetImportWorker(QObject):
    """Worker for asset import."""
    
    finished = Signal(str, bool, str, object)  # asset_id, success, error, metadata
    progress = Signal(int)
    status_update = Signal(str)
    
    def __init__(self, asset_manager: AssetManager, file_path: Path):
        super().__init__()
        self.asset_manager = asset_manager
        self.file_path = file_path
    
    def run(self) -> None:
        try:
            self.progress.emit(10)
            self.status_update.emit("Validating asset...")
            
            # Import asset
            metadata = self.asset_manager.import_asset(self.file_path)
            
            self.progress.emit(100)
            self.finished.emit(metadata.asset_id, True, "", {"metadata": metadata})
        except Exception as e:
            self.finished.emit("", False, str(e), {})


class AssetTransformWorker(QObject):
    """Worker for asset transformation."""
    
    finished = Signal(str, bool, str)
    progress = Signal(int)
    
    def __init__(self, asset_manager: AssetManager, instance_id: str, 
                 position: tuple[float, float], rotation: float, scale: float):
        super().__init__()
        self.asset_manager = asset_manager
        self.instance_id = instance_id
        self.position = position
        self.rotation = rotation
        self.scale = scale
    
    def run(self) -> None:
        try:
            self.progress.emit(50)
            self.asset_manager.move_instance(
                self.instance_id,
                CorePoint2D(x=int(self.position[0] * 2), y=int(self.position[1] * 2)),
                self.rotation
            )
            self.progress.emit(100)
            self.finished.emit(self.instance_id, True, "")
        except Exception as e:
            self.finished.emit(self.instance_id, False, str(e))


class AssetManagerPanel(QWidget):
    """3D Asset Management Panel."""
    
    assetImported = Signal(str)  # asset_id
    assetPlaced = Signal(str)    # instance_id
    assetSelected = Signal(str)  # asset_id or instance_id
    
    def __init__(self, asset_manager: AssetManager = None, provenance_manager: AssetProvenance = None):
        super().__init__()
        
        self.asset_manager = asset_manager or AssetManager(Path.home() / "ai_architect_assets")
        self.provenance_manager = provenance_manager or ProvenanceManager()
        self.asset_registry = AssetRegistry(self.provenance_manager)
        
        self.current_cas: Any = None
        self.current_project_path: Path = Path.cwd()
        
        self._setup_ui()
        self._connect_signals()
        self._refresh_asset_list()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Toolbar
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        
        self.btn_import = QPushButton("Import Asset")
        self.btn_import.clicked.connect(self._import_asset)
        toolbar.addWidget(self.btn_import)
        
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self._refresh_asset_list)
        toolbar.addWidget(self.btn_refresh)
        
        toolbar.addStretch()
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All", "GLTF/GLB", "OBJ", "STEP", "FBX"])
        self.filter_combo.currentTextChanged.connect(self._filter_assets)
        toolbar.addWidget(self.filter_combo)
        
        # Splitter: Asset Library | Asset Details
        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter)
        
        # Left: Asset Library
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        
        library_group = QGroupBox("Asset Library")
        library_layout = QVBoxLayout(library_group)
        left_layout.addWidget(library_group)
        
        self.asset_tree = QTreeWidget()
        self.asset_tree.setHeaderLabels(["Asset", "Format", "Size", "Status"])
        self.asset_tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.asset_tree.itemSelectionChanged.connect(self._on_asset_selected)
        self.asset_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.asset_tree.customContextMenuRequested.connect(self._show_asset_context_menu)
        library_layout.addWidget(self.asset_tree)
        
        left_widget.setMinimumWidth(300)
        splitter.addWidget(left_widget)
        
        # Right: Asset Details / Placement
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        # Tabs for details and placement
        tabs = QTabWidget()
        right_layout.addWidget(tabs)
        
        # Details tab
        details_widget = QWidget()
        details_layout = QFormLayout(details_widget)
        
        self.lbl_asset_name = QLabel("")
        details_layout.addRow("Name:", self.lbl_asset_name)
        
        self.lbl_asset_format = QLabel("")
        details_layout.addRow("Format:", self.lbl_asset_format)
        
        self.lbl_asset_size = QLabel("")
        details_layout.addRow("File Size:", self.lbl_asset_size)
        
        self.lbl_asset_bbox = QLabel("")
        details_layout.addRow("Bounding Box:", self.lbl_asset_bbox)
        
        self.lbl_asset_scale = QLabel("")
        details_layout.addRow("Scale:", self.lbl_asset_scale)
        
        self.lbl_asset_license = QLabel("")
        details_layout.addRow("License:", self.lbl_asset_license)
        
        self.lbl_asset_author = QLabel("")
        details_layout.addRow("Author:", self.lbl_asset_author)
        
        self.lbl_asset_hash = QLabel("")
        details_layout.addRow("SHA-256:", self.lbl_asset_hash)
        
        self.lbl_asset_status = QLabel("")
        details_layout.addRow("Status:", self.lbl_asset_status)
        
        tabs.addTab(details_widget, "Details")
        
        # Placement tab
        placement_widget = QWidget()
        placement_layout = QVBoxLayout(placement_widget)
        
        placement_group = QGroupBox("Place in Project")
        placement_layout = QFormLayout(placement_group)
        placement_layout.addWidget(placement_group)
        
        self.placement_x = QDoubleSpinBox()
        self.placement_x.setRange(-10000000, 10000000)
        self.placement_x.setSuffix(" mm")
        self.placement_x.setDecimals(1)
        placement_layout.addRow("X Position:", self.placement_x)
        
        self.placement_y = QDoubleSpinBox()
        self.placement_y.setRange(-10000000, 10000000)
        self.placement_y.setSuffix(" mm")
        self.placement_y.setDecimals(1)
        placement_layout.addRow("Y Position:", self.placement_y)
        
        self.placement_rotation = QDoubleSpinBox()
        self.placement_rotation.setRange(0, 360)
        self.placement_rotation.setSuffix(" °")
        self.placement_rotation.setDecimals(1)
        placement_layout.addRow("Rotation:", self.placement_rotation)
        
        self.placement_scale = QDoubleSpinBox()
        self.placement_scale.setRange(0.01, 100.0)
        self.placement_scale.setValue(1.0)
        self.placement_scale.setDecimals(2)
        placement_layout.addRow("Scale:", self.placement_scale)
        
        self.placement_host = QComboBox()
        placement_layout.addRow("Host Entity:", self.placement_host)
        
        btn_place = QPushButton("Place Asset")
        btn_place.clicked.connect(self._place_asset)
        placement_layout.addRow(btn_place)
        
        # Instances table
        instances_group = QGroupBox("Placed Instances")
        instances_layout = QVBoxLayout(instances_group)
        
        self.instances_table = QTableWidget()
        self.instances_table.setColumnCount(6)
        self.instances_table.setHorizontalHeaderLabels([
            "Instance ID", "Asset", "Position", "Rotation", "Scale", "Host"
        ])
        self.instances_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.instances_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        instances_layout.addWidget(self.instances_table)
        
        btn_remove = QPushButton("Remove Selected")
        btn_remove.clicked.connect(self._remove_instance)
        instances_layout.addWidget(btn_remove)
        
        placement_layout.addWidget(instances_group)
        
        tabs.addTab(placement_widget, "Placement")
        
        # Provenance tab
        prov_widget = QWidget()
        prov_layout = QFormLayout(prov_widget)
        
        self.prov_license = QLabel("")
        prov_layout.addRow("License:", self.prov_license)
        
        self.prov_author = QLabel("")
        prov_layout.addRow("Author:", self.prov_author)
        
        self.prov_source = QLabel("")
        prov_layout.addRow("Source:", self.prov_source)
        
        self.prov_cost = QLabel("")
        prov_layout.addRow("Cost:", self.prov_cost)
        
        self.prov_rights = QLabel("")
        prov_layout.addRow("Usage Rights:", self.prov_rights)
        
        self.prov_verified = QLabel("")
        prov_layout.addRow("Verified:", self.prov_verified)
        
        self.prov_attribution = QLabel("")
        prov_layout.addRow("Attribution:", self.prov_attribution)
        
        tabs.addTab(prov_widget, "Provenance")
        
        right_widget.setMinimumWidth(400)
        splitter.addWidget(right_widget)
        
        splitter.setSizes([300, 500])
    
    def set_project(self, cas: Any, project_path: Path) -> None:
        """Set the current project context."""
        self.current_cas = cas
        self.current_project_path = Path.cwd() if not cas else Path.cwd()
        
        # Update host combo
        self._update_host_combo()
        
        # Refresh instances
        self._refresh_instances()
    
    def _update_host_combo(self) -> None:
        """Update host entity combo box."""
        self.placement_host.clear()
        self.placement_host.addItem("Floor", "floor")
        
        if self.current_cas:
            for room in self.current_cas.rooms:
                self.placement_host.addItem(f"Room: {room.name} ({room.id[:8]})", f"room:{room.id}")
            for wall in self.current_cas.walls:
                self.placement_host.addItem(f"Wall: {wall.id[:8]}", f"wall:{wall.id}")
            for floor in self.current_cas.floors:
                self.placement_host.addItem(f"Floor: {floor.name} ({floor.id[:8]})", f"floor:{floor.id}")
    
    def _connect_signals(self) -> None:
        pass
    
    def _refresh_asset_list(self) -> None:
        """Refresh the asset library tree."""
        self.asset_tree.clear()
        
        # Group by format
        format_groups: dict[str, QTreeWidgetItem] = {}
        for fmt in AssetFormat:
            item = QTreeWidgetItem(self.asset_tree, [fmt.value.upper(), "", "", ""])
            format_groups[fmt] = item
        
        for asset in self.asset_manager.list_assets():
            fmt = asset.format
            parent = format_groups.get(fmt, self.asset_tree)
            
            item = QTreeWidgetItem(parent, [
                asset.name,
                fmt.value,
                f"{asset.file_size / 1024:.1f} KB",
                asset.status.value
            ])
            item.setData(0, Qt.UserRole, asset.asset_id)
            
            # Color by status
            if asset.status == AssetStatus.IMPORTED:
                item.setForeground(3, QColor("#ffaa00"))
            elif asset.status == AssetStatus.VALIDATED:
                item.setForeground(3, QColor("#00aa00"))
            elif asset.status == AssetStatus.PLACED:
                item.setForeground(3, QColor("#0000ff"))
            elif asset.status == AssetStatus.ARCHIVED:
                item.setForeground(3, QColor("#888888"))
        
        self.asset_tree.expandAll()
    
    def _filter_assets(self, filter_text: str) -> None:
        """Filter assets by format."""
        for i in range(self.asset_tree.topLevelItemCount()):
            item = self.asset_tree.topLevelItem(i)
            if filter_text == "All" or item.text(0).lower() == filter_text.lower():
                item.setHidden(False)
            else:
                item.setHidden(True)
    
    def _on_asset_selected(self) -> None:
        """Handle asset selection."""
        items = self.asset_tree.selectedItems()
        if not items:
            return
        
        item = items[0]
        asset_id = item.data(0, Qt.UserRole)
        if not asset_id:
            return
        
        asset = self.asset_manager.get_asset(asset_id)
        if not asset:
            return
        
        # Update details
        self.lbl_asset_name.setText(asset.name)
        self.lbl_asset_format.setText(asset.format.value)
        self.lbl_asset_size.setText(f"{asset.file_size / 1024:.1f} KB")
        
        if asset.bounding_box:
            bbox = asset.bounding_box
            self.lbl_asset_bbox.setText(
                f"{bbox.width * 0.5:.0f} x {bbox.height * 0.5:.0f} x {bbox.height * 0.5:.0f} mm"
            )
        else:
            self.lbl_asset_bbox.setText("N/A")
        
        self.lbl_asset_scale.setText(f"{asset.scale}")
        self.lbl_asset_license.setText(asset.license or "Unknown")
        self.lbl_asset_author.setText(asset.author or "Unknown")
        self.lbl_asset_hash.setText(asset.file_hash[:16] + "...")
        self.lbl_asset_status.setText(asset.status.value)
        
        # Update provenance tab
        prov = self.asset_registry.get_asset_provenance(asset.asset_id)
        if prov:
            self.prov_license.setText(prov.license or "Unknown")
            self.prov_author.setText(prov.author or "Unknown")
            self.prov_source.setText(prov.source_url or "Unknown")
            self.prov_cost.setText(f"{prov.cost} {prov.currency}")
            
            rights = ", ".join(prov.usage_rights) if prov.usage_rights else "Unknown"
            self.prov_rights.setText(rights)
            
            self.prov_verified.setText("Yes" if prov.verified else "No")
            if prov.verified:
                self.prov_verified.setStyleSheet("color: green;")
            
            self.prov_attribution.setText(prov.attribution_text or "None required")
        else:
            self.prov_license.setText("No provenance record")
            self.prov_author.setText("")
            self.prov_source.setText("")
            self.prov_cost.setText("")
            self.prov_rights.setText("")
            self.prov_verified.setText("")
            self.prov_attribution.setText("")
        
        # Emit signal
        self.assetSelected.emit(asset.asset_id)
    
    def _show_asset_context_menu(self, pos) -> None:
        """Show context menu for asset."""
        item = self.asset_tree.itemAt(pos)
        if not item:
            return
        
        menu = QMenu(self)
        
        action_place = menu.addAction("Place in Project")
        action_place.triggered.connect(lambda: self._place_selected_asset(item))
        
        action_validate = menu.addAction("Validate")
        action_validate.triggered.connect(lambda: self._validate_selected_asset(item))
        
        action_delete = menu.addAction("Delete")
        action_delete.triggered.connect(lambda: self._delete_selected_asset(item))
        
        menu.exec(self.asset_tree.viewport().mapToGlobal(pos))
    
    def _place_selected_asset(self, item: QTreeWidgetItem) -> None:
        asset_id = item.data(0, Qt.UserRole)
        if not asset_id:
            return
        
        # Switch to placement tab and pre-fill
        # This would be handled by the UI
        pass
    
    def _validate_selected_asset(self, item: QTreeWidgetItem) -> None:
        asset_id = item.data(0, Qt.UserRole)
        if not asset_id:
            return
        
        asset = self.asset_manager.get_asset(asset_id)
        if not asset:
            return
        
        from ..assets.validator import validate_asset
        valid, errors, metadata = validate_asset(asset.file_path)
        
        if valid:
            asset.status = AssetStatus.VALIDATED
            self._refresh_asset_list()
            QMessageBox.information(self, "Validation", "Asset is valid!")
        else:
            QMessageBox.warning(self, "Validation Failed", "\n".join(errors))
    
    def _delete_selected_asset(self, item: QTreeWidgetItem) -> None:
        asset_id = item.data(0, Qt.UserRole)
        if not asset_id:
            return
        
        reply = QMessageBox.question(
            self, "Delete Asset",
            f"Delete asset {asset_id[:8]}? This cannot be undone.",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.asset_manager.delete_asset(asset_id, force=True)
            self._refresh_asset_list()
    
    def _import_asset(self) -> None:
        """Import a new asset."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import 3D Asset",
            str(Path.home()),
            "3D Assets (*.gltf *.glb *.obj *.step *.stp *.fbx *.dae);;All Files (*)"
        )
        
        if not file_path:
            return
        
        # Show progress
        self.progress = QProgressBar()
        self.layout().addWidget(self.progress)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        
        self.worker = AssetImportWorker(self.asset_manager, Path(file_path))
        self.worker.finished.connect(self._on_import_finished)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.status_update.connect(self.statusBar().showMessage if hasattr(self, 'statusBar') else lambda x: None)
        
        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()
    
    def _on_import_finished(self, asset_id: str, success: bool, error: str, metadata: dict) -> None:
        if hasattr(self, 'progress'):
            self.progress.setVisible(False)
        
        if success:
            QMessageBox.information(self, "Import Successful", f"Asset imported: {asset_id[:8]}")
            self._refresh_asset_list()
            self.assetImported.emit(asset_id)
        else:
            QMessageBox.critical(self, "Import Failed", f"Failed to import asset: {error}")
    
    def _place_asset(self) -> None:
        """Place asset instance in project."""
        # Get selected asset
        items = self.asset_tree.selectedItems()
        if not items:
            QMessageBox.warning(self, "Warning", "No asset selected")
            return
        
        item = items[0]
        asset_id = item.data(0, Qt.UserRole)
        if not asset_id:
            return
        
        asset = self.asset_manager.get_asset(asset_id)
        if not asset:
            QMessageBox.warning(self, "Warning", "Asset not found")
            return
        
        # Validate placement
        x = self.placement_x.value()
        y = self.placement_y.value()
        rotation = self.placement_rotation.value()
        scale = self.placement_scale.value()
        host_data = self.placement_host.currentData()
        
        if not host_data:
            QMessageBox.warning(self, "Warning", "Please select a host entity")
            return
        
        # Create instance
        instance = self.asset_manager.place_asset(
            asset_id=asset_id,
            position=CorePoint2D(x=int(x * 2), y=int(y * 2)),
            rotation=rotation,
            scale=scale,
            host_entity_id=host_data.split(":")[1] if ":" in host_data else None,
            host_type=host_data.split(":")[0] if ":" in host_data else "room",
            placed_by="user"
        )
        
        self.assetPlaced.emit(instance.instance_id)
        self._refresh_instances()
        QMessageBox.information(self, "Placed", f"Asset placed: {instance.instance_id[:8]}")
    
    def _remove_instance(self) -> None:
        """Remove selected instance."""
        rows = self.instances_table.selectedItems()
        if not rows:
            return
        
        row = rows[0].row()
        instance_id = self.instances_table.item(row, 0).text()
        
        reply = QMessageBox.question(
            self, "Remove Instance",
            f"Remove instance {instance_id[:8]}?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.asset_manager.remove_instance(instance_id)
            self._refresh_instances()
    
    def _refresh_instances(self) -> None:
        """Refresh instances table."""
        if not self.current_cas:
            return
        
        instances = self.asset_manager.list_instances()
        
        self.instances_table.setRowCount(len(instances))
        for row, instance in enumerate(instances):
            self.instances_table.setItem(row, 0, QTableWidgetItem(instance.instance_id[:16]))
            self.instances_table.setItem(row, 1, QTableWidgetItem(instance.asset_id[:16]))
            self.instances_table.setItem(row, 2, QTableWidgetItem(f"{instance.position.x}, {instance.position.y}"))
            self.instances_table.setItem(row, 3, QTableWidgetItem(f"{instance.rotation:.1f}°"))
            self.instances_table.setItem(row, 4, QTableWidgetItem(f"{instance.scale:.2f}"))
            self.instances_table.setItem(row, 5, QTableWidgetItem(f"{instance.host_type}:{instance.host_entity_id[:8] if instance.host_entity_id else 'None'}"))
    
    def _on_asset_selected(self) -> None:
        items = self.asset_tree.selectedItems()
        if items:
            self._on_asset_selected()


def create_asset_manager_panel(asset_manager: Any = None, provenance_manager: Any = None) -> AssetManagerPanel:
    return AssetManagerPanel(asset_manager, provenance_manager)