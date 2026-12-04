"""Requirements Editor."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem,
    QLabel, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit,
    QPushButton, QGroupBox, QFormLayout, QScrollArea, QSplitter,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, Signal, Slot


class RequirementsEditor(QWidget):
    """Requirements editor panel."""
    
    requirementsChanged = Signal()
    
    def __init__(self):
        super().__init__()
        
        self.project_id: str | None = None
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Toolbar
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        
        self.btn_add_plot = QPushButton("Add Plot")
        self.btn_add_plot.clicked.connect(self._add_plot)
        toolbar.addWidget(self.btn_add_plot)
        
        self.btn_add_building = QPushButton("Add Building")
        self.btn_add_building.clicked.connect(self._add_building)
        toolbar.addWidget(self.btn_add_building)
        
        self.btn_add_floor = QPushButton("Add Floor")
        self.btn_add_floor.clicked.connect(self._add_floor)
        toolbar.addWidget(self.btn_add_floor)
        
        self.btn_add_room = QPushButton("Add Room")
        self.btn_add_room.clicked.connect(self._add_room)
        toolbar.addWidget(self.btn_add_room)
        
        toolbar.addStretch()
        
        self.btn_save = QPushButton("Save Requirements")
        self.btn_save.clicked.connect(self._save)
        toolbar.addWidget(self.btn_save)
        
        # Splitter: Tree view | Detail view
        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter)
        
        # Left: Requirements tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Requirement", "Type", "Classification", "Status"])
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.setMinimumWidth(300)
        splitter.addWidget(self.tree)
        
        # Right: Detail editor
        detail = QWidget()
        detail_layout = QVBoxLayout(detail)
        
        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        detail_layout.addWidget(self.detail_scroll)
        
        self.detail_widget = QLabel("Select a requirement to edit")
        self.detail_widget.setAlignment(Qt.AlignCenter)
        self.detail_scroll.setWidget(self.detail_widget)
        
        splitter.addWidget(detail)
        splitter.setSizes([300, 500])
    
    def load_project(self, project: Any) -> None:
        """Load project requirements."""
        self.project_id = project.id if hasattr(project, 'id') else None
        self._populate_tree()
    
    def _populate_tree(self) -> None:
        """Populate tree with requirement categories."""
        self.tree.clear()
        
        categories = [
            ("Plot", "plot", [
                ("Area", "area"),
                ("Frontage", "frontage"),
                ("Setbacks", "setbacks"),
            ]),
            ("Building", "building", [
                ("Floors", "floors"),
                ("Total Area", "total_area"),
                ("Style", "style"),
            ]),
            ("Floors", "floors", []),
            ("Rooms", "rooms", []),
            ("Dimensions", "dimensions", []),
            ("Orientation", "orientation", []),
            ("Access", "access", []),
            ("Circulation", "circulation", []),
            ("Budget", "budget", []),
            ("Style", "style", []),
            ("Jurisdiction", "jurisdiction", []),
        ]
        
        for cat_name, cat_type, sub_items in categories:
            cat_item = QTreeWidgetItem([cat_name, cat_type, "", ""])
            cat_item.setData(0, Qt.UserRole, {"type": cat_type})
            self.tree.addTopLevelItem(cat_item)
            
            for sub_name, sub_type in sub_items:
                sub_item = QTreeWidgetItem([sub_name, sub_type, "", ""])
                sub_item.setData(0, Qt.UserRole, {"type": sub_type, "parent": cat_type})
                cat_item.addChild(sub_item)
        
        self.tree.expandAll()
    
    def _on_selection_changed(self) -> None:
        """Handle tree selection change."""
        items = self.tree.selectedItems()
        if not items:
            self.detail_widget = QLabel("Select a requirement to edit")
            self.detail_scroll.setWidget(self.detail_widget)
            return
        
        item = items[0]
        data = item.data(0, Qt.UserRole)
        
        # Create detail editor based on type
        self._create_detail_editor(data)
    
    def _create_detail_editor(self, data: dict) -> None:
        """Create detail editor widget."""
        req_type = data.get("type", "unknown")
        
        # Clear current detail
        old = self.detail_scroll.takeWidget()
        if old:
            old.deleteLater()
        
        editor = QWidget()
        layout = QFormLayout(editor)
        
        # Common fields
        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText("Requirement name")
        layout.addRow("Name:", self.edit_name)
        
        self.edit_classification = QComboBox()
        self.edit_classification.addItems(["mandatory", "preferred", "optional", "unsupported", "unresolved"])
        layout.addRow("Classification:", self.edit_classification)
        
        self.edit_description = QTextEdit()
        self.edit_description.setMaximumHeight(80)
        layout.addRow("Description:", self.edit_description)
        
        # Type-specific fields
        if req_type == "plot":
            self.edit_min_area = QDoubleSpinBox()
            self.edit_min_area.setSuffix(" m²")
            self.edit_min_area.setRange(0, 1000000)
            layout.addRow("Min Area:", self.edit_min_area)
            
            self.edit_max_area = QDoubleSpinBox()
            self.edit_max_area.setSuffix(" m²")
            self.edit_max_area.setRange(0, 1000000)
            layout.addRow("Max Area:", self.edit_max_area)
            
        elif req_type == "building":
            self.edit_floors = QSpinBox()
            self.edit_floors.setRange(1, 10)
            layout.addRow("Floors:", self.edit_floors)
            
        elif req_type == "room":
            self.edit_room_type = QComboBox()
            self.edit_room_type.addItems(["bedroom", "living", "kitchen", "bathroom", "office", "dining", "corridor", "storage"])
            layout.addRow("Room Type:", self.edit_room_type)
            
            self.edit_min_area = QDoubleSpinBox()
            self.edit_min_area.setSuffix(" m²")
            self.edit_min_area.setRange(0, 1000)
            layout.addRow("Min Area:", self.edit_min_area)
        
        # Buttons
        btn_layout = QHBoxLayout()
        self.btn_save_req = QPushButton("Save")
        self.btn_save_req.clicked.connect(self._save_requirement)
        btn_layout.addWidget(self.btn_save_req)
        
        self.btn_delete_req = QPushButton("Delete")
        self.btn_delete_req.clicked.connect(self._delete_requirement)
        btn_layout.addWidget(self.btn_delete_req)
        
        layout.addRow(btn_layout)
        
        self.detail_scroll.setWidget(editor)
    
    def _add_plot(self) -> None:
        # Add plot requirement
        pass
    
    def _add_building(self) -> None:
        pass
    
    def _add_floor(self) -> None:
        pass
    
    def _add_room(self) -> None:
        pass
    
    def _save_requirement(self) -> None:
        pass
    
    def _delete_requirement(self) -> None:
        pass
    
    def _save(self) -> None:
        self.requirementsChanged.emit()