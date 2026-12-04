"""Export Manager Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QFormLayout,
    QCheckBox, QSpinBox, QComboBox, QPushButton, QLabel,
    QFileDialog, QMessageBox, QProgressBar, QListWidget, QListWidgetItem
)
from PySide6.QtCore import Qt, Signal, Slot


class ExportManagerPanel(QWidget):
    """Export manager panel."""
    
    exportRequested = Signal(dict)  # export_options
    
    def __init__(self):
        super().__init__()
        
        self.project_id: str | None = None
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Export formats
        formats_group = QGroupBox("Export Formats")
        formats_layout = QFormLayout(formats_group)
        layout.addWidget(formats_group)
        
        self.chk_pdf = QCheckBox("PDF Drawings")
        self.chk_pdf.setChecked(True)
        formats_layout.addRow(self.chk_pdf)
        
        self.chk_dxf = QCheckBox("DXF Drawings")
        self.chk_dxf.setChecked(True)
        formats_layout.addRow(self.chk_dxf)
        
        self.chk_fcstd = QCheckBox("FreeCAD Model (FCStd)")
        self.chk_fcstd.setChecked(True)
        formats_layout.addRow(self.chk_fcstd)
        
        self.chk_visualizations = QCheckBox("Visualizations")
        formats_layout.addRow(self.chk_visualizations)
        
        self.chk_schedules = QCheckBox("Schedules")
        self.chk_schedules.setChecked(True)
        formats_layout.addRow(self.chk_schedules)
        
        self.chk_report = QCheckBox("Validation Report")
        formats_layout.addRow(self.chk_report)
        
        # Drawing selection
        drawings_group = QGroupBox("Drawings to Export")
        drawings_layout = QVBoxLayout(drawings_group)
        layout.addWidget(drawings_group)
        
        self.drawing_list = QListWidget()
        self.drawing_list.setSelectionMode(QListWidget.MultiSelection)
        drawings = [
            "Floor Plan",
            "Dimensioned Floor Plan",
            "Wall Layout",
            "Reflected Ceiling Plan",
            "Roof Plan",
            "Site Plan",
        ]
        for d in drawings:
            item = QListWidgetItem(d)
            item.setCheckState(Qt.Checked)
            self.drawing_list.addItem(item)
        drawings_layout.addWidget(self.drawing_list)
        
        # Options
        options_group = QGroupBox("Options")
        options_layout = QFormLayout(options_group)
        layout.addWidget(options_group)
        
        self.cmb_scale = QComboBox()
        self.cmb_scale.addItems(["1:50", "1:100", "1:200", "1:500"])
        self.cmb_scale.setCurrentText("1:100")
        options_layout.addRow("Drawing Scale:", self.cmb_scale)
        
        self.chk_dimensions = QCheckBox("Include Dimensions")
        self.chk_dimensions.setChecked(True)
        options_layout.addRow(self.chk_dimensions)
        
        self.chk_annotations = QCheckBox("Include Annotations")
        self.chk_annotations.setChecked(True)
        options_layout.addRow(self.chk_annotations)
        
        self.chk_grid = QCheckBox("Show Grid")
        options_layout.addRow(self.chk_grid)
        
        # Output location
        output_group = QGroupBox("Output")
        output_layout = QVBoxLayout(output_group)
        layout.addWidget(output_group)
        
        out_layout = QHBoxLayout()
        self.txt_output = QLineEdit()
        self.txt_output.setPlaceholderText("Select output directory...")
        out_layout.addWidget(self.txt_output)
        
        self.btn_browse = QPushButton("Browse")
        self.btn_browse.clicked.connect(self._browse_output)
        out_layout.addWidget(self.btn_browse)
        output_layout.addLayout(out_layout)
        
        self.chk_zip = QCheckBox("Create ZIP archive")
        output_layout.addWidget(self.chk_zip)
        
        # Progress
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        
        # Buttons
        btn_layout = QHBoxLayout()
        layout.addLayout(btn_layout)
        
        self.btn_preview = QPushButton("Preview")
        self.btn_preview.clicked.connect(self._preview)
        btn_layout.addWidget(self.btn_preview)
        
        btn_layout.addStretch()
        
        self.btn_export = QPushButton("Export")
        self.btn_export.clicked.connect(self._export)
        self.btn_export.setStyleSheet("QPushButton { background-color: #4CAF50; color: white; font-weight: bold; padding: 8px; }")
        btn_layout.addWidget(self.btn_export)
    
    def _browse_output(self) -> None:
        """Browse for output directory."""
        dir_path = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if dir_path:
            self.txt_output.setText(dir_path)
    
    def _preview(self) -> None:
        """Preview exports."""
        QMessageBox.information(self, "Preview", "Export preview not yet implemented")
    
    def _export(self) -> None:
        """Start export."""
        if not self.txt_output.text():
            QMessageBox.warning(self, "Warning", "Please select output directory")
            return
        
        # Collect options
        options = {
            "formats": {
                "pdf": self.chk_pdf.isChecked(),
                "dxf": self.chk_dxf.isChecked(),
                "fcstd": self.chk_fcstd.isChecked(),
                "visualizations": self.chk_visualizations.isChecked(),
                "schedules": self.chk_schedules.isChecked(),
                "report": self.chk_report.isChecked(),
            },
            "drawings": [
                self.drawing_list.item(i).text()
                for i in range(self.drawing_list.count())
                if self.drawing_list.item(i).checkState() == Qt.Checked
            ],
            "scale": self.cmb_scale.currentText(),
            "dimensions": self.chk_dimensions.isChecked(),
            "annotations": self.chk_annotations.isChecked(),
            "grid": self.chk_grid.isChecked(),
            "output_dir": self.txt_output.text(),
            "zip": self.chk_zip.isChecked(),
        }
        
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.btn_export.setEnabled(False)
        
        self.exportRequested.emit(options)
    
    def set_export_complete(self, success: bool, message: str = "") -> None:
        """Called when export completes."""
        self.progress.setVisible(False)
        self.btn_export.setEnabled(True)
        
        if success:
            QMessageBox.information(self, "Export Complete", message or "Export completed successfully")
        else:
            QMessageBox.critical(self, "Export Failed", message or "Export failed")