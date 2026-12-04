"""Properties Panel."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QLabel, QLineEdit, QSpinBox,
    QDoubleSpinBox, QComboBox, QTextEdit, QPushButton, QScrollArea,
    QGroupBox, QCheckBox
)
from PySide6.QtCore import Qt, Signal, Slot


class PropertiesPanel(QWidget):
    """Properties panel for selected entities."""
    
    propertyChanged = Signal(str, str, object)  # entity_id, property_name, value
    
    def __init__(self):
        super().__init__()
        
        self.current_entity_id: str | None = None
        self.current_entity_type: str | None = None
        self._widgets: dict[str, Any] = {}
        
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Scroll area for form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)
        
        self.form_widget = QWidget()
        self.form_layout = QFormLayout(self.form_widget)
        scroll.setWidget(self.form_widget)
        
        # No selection label
        self.no_selection_label = QLabel("No entity selected")
        self.no_selection_label.setAlignment(Qt.AlignCenter)
        self.no_selection_label.setStyleSheet("color: #888; padding: 20px;")
        layout.addWidget(self.no_selection_label)
        self.form_widget.hide()
    
    def set_entity(self, entity_id: str, entity_type: str, properties: dict) -> None:
        """Set entity to display properties for."""
        self.current_entity_id = entity_id
        self.current_entity_type = entity_type
        
        # Clear existing widgets
        self._clear_form()
        
        if not properties:
            self.no_selection_label.setText(f"No properties for {entity_type}")
            self.no_selection_label.show()
            self.form_widget.hide()
            return
        
        self.no_selection_label.hide()
        self.form_widget.show()
        
        # Create widgets for each property
        for key, value in properties.items():
            self._add_property_widget(key, value)
    
    def _clear_form(self) -> None:
        """Clear form widgets."""
        while self.form_layout.count():
            item = self.form_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._widgets.clear()
    
    def _add_property_widget(self, key: str, value: Any) -> None:
        """Add widget for property."""
        label = QLabel(key.replace("_", " ").title())
        
        if isinstance(value, bool):
            widget = QCheckBox()
            widget.setChecked(value)
            widget.toggled.connect(lambda v, k=key: self._on_property_changed(k, v))
        elif isinstance(value, int):
            widget = QSpinBox()
            widget.setRange(-1000000, 1000000)
            widget.setValue(value)
            widget.valueChanged.connect(lambda v, k=key: self._on_property_changed(k, v))
        elif isinstance(value, float):
            widget = QDoubleSpinBox()
            widget.setRange(-1000000, 1000000)
            widget.setDecimals(3)
            widget.setValue(value)
            widget.valueChanged.connect(lambda v, k=key: self._on_property_changed(k, v))
        elif isinstance(value, str):
            if len(value) > 100:
                widget = QTextEdit()
                widget.setPlainText(value)
                widget.setMaximumHeight(80)
                widget.textChanged.connect(lambda k=key, w=widget: self._on_text_changed(k, w))
            else:
                widget = QLineEdit()
                widget.setText(value)
                widget.textChanged.connect(lambda v, k=key: self._on_property_changed(k, v))
        else:
            # Default to string representation
            widget = QLineEdit()
            widget.setText(str(value))
            widget.setReadOnly(True)
        
        self._widgets[key] = widget
        self.form_layout.addRow(label, widget)
    
    def _on_property_changed(self, key: str, value: Any) -> None:
        if self.current_entity_id:
            self.propertyChanged.emit(self.current_entity_id, key, value)
    
    def _on_text_changed(self, key: str, widget: QTextEdit) -> None:
        self._on_property_changed(key, widget.toPlainText())
    
    def clear(self) -> None:
        """Clear current entity."""
        self.current_entity_id = None
        self.current_entity_type = None
        self._clear_form()
        self.no_selection_label.setText("No entity selected")
        self.no_selection_label.show()
        self.form_widget.hide()