"""Settings Dialog."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget,
    QFormLayout, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox,
    QCheckBox, QPushButton, QLabel, QFileDialog, QMessageBox,
    QGroupBox, QListWidget, QListWidgetItem, QTextEdit
)
from PySide6.QtCore import Qt, Signal, Slot

from ..config.settings import Settings


class SettingsDialog(QDialog):
    """Application settings dialog."""
    
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        
        self.settings = settings
        self.original_settings = Settings.load()  # For cancel
        
        self.setWindowTitle("Settings")
        self.setMinimumSize(600, 500)
        
        self._setup_ui()
        self._load_settings()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Tab widget
        tabs = QTabWidget()
        layout.addWidget(tabs)
        
        # General tab
        general = QWidget()
        general_layout = QFormLayout(general)
        tabs.addTab(general, "General")
        
        self.edit_theme = QComboBox()
        self.edit_theme.addItems(["System", "Light", "Dark"])
        general_layout.addRow("Theme:", self.edit_theme)
        
        self.edit_language = QComboBox()
        self.edit_language.addItems(["en", "de", "fr", "es"])
        general_layout.addRow("Language:", self.edit_language)
        
        self.chk_autosave = QCheckBox("Auto-save enabled")
        general_layout.addRow(self.chk_autosave)
        
        self.spin_autosave = QSpinBox()
        self.spin_autosave.setSuffix(" seconds")
        self.spin_autosave.setRange(30, 3600)
        general_layout.addRow("Auto-save interval:", self.spin_autosave)
        
        self.chk_grid = QCheckBox("Show grid")
        general_layout.addRow(self.chk_grid)
        
        self.spin_grid = QDoubleSpinBox()
        self.spin_grid.setSuffix(" mm")
        self.spin_grid.setRange(10, 10000)
        general_layout.addRow("Grid snap:", self.spin_grid)
        
        # Solver tab
        solver = QWidget()
        solver_layout = QFormLayout(solver)
        tabs.addTab(solver, "Solver")
        
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setSuffix(" seconds")
        self.spin_timeout.setRange(1, 300)
        solver_layout.addRow("Default timeout:", self.spin_timeout)
        
        self.spin_max_candidates = QSpinBox()
        self.spin_max_candidates.setRange(1, 100)
        solver_layout.addRow("Max candidates:", self.spin_max_candidates)
        
        self.chk_incremental = QCheckBox("Enable incremental solving")
        solver_layout.addRow(self.chk_incremental)
        
        self.spin_seed = QSpinBox()
        self.spin_seed.setRange(0, 2147483647)
        solver_layout.addRow("Deterministic seed:", self.spin_seed)
        
        # FreeCAD tab
        freecad = QWidget()
        fc_layout = QFormLayout(freecad)
        tabs.addTab(freecad, "FreeCAD")
        
        self.edit_fc_path = QLineEdit()
        self.edit_fc_path.setPlaceholderText("freecad")
        btn_fc_browse = QPushButton("Browse")
        btn_fc_browse.clicked.connect(lambda: self._browse(self.edit_fc_path))
        fc_path_layout = QHBoxLayout()
        fc_path_layout.addWidget(self.edit_fc_path)
        fc_path_layout.addWidget(btn_fc_browse)
        fc_layout.addRow("FreeCAD executable:", fc_path_layout)
        
        self.spin_fc_timeout = QSpinBox()
        self.spin_fc_timeout.setSuffix(" seconds")
        self.spin_fc_timeout.setRange(10, 600)
        fc_layout.addRow("Command timeout:", self.spin_fc_timeout)
        
        self.spin_fc_heartbeat = QSpinBox()
        self.spin_fc_heartbeat.setSuffix(" seconds")
        self.spin_fc_heartbeat.setRange(5, 120)
        fc_layout.addRow("Heartbeat interval:", self.spin_fc_heartbeat)
        
        self.spin_fc_restarts = QSpinBox()
        self.spin_fc_restarts.setRange(0, 10)
        fc_layout.addRow("Max restarts:", self.spin_fc_restarts)
        
        self.chk_fc_headless = QCheckBox("Use headless mode")
        fc_layout.addRow(self.chk_fc_headless)
        
        # Drawing tab
        drawing = QWidget()
        dwg_layout = QFormLayout(drawing)
        tabs.addTab(drawing, "Drawing")
        
        self.cmb_default_scale = QComboBox()
        self.cmb_default_scale.addItems(["1:50", "1:100", "1:200", "1:500"])
        dwg_layout.addRow("Default scale:", self.cmb_default_scale)
        
        self.spin_line_thin = QDoubleSpinBox()
        self.spin_line_thin.setSuffix(" mm")
        self.spin_line_thin.setDecimals(2)
        self.spin_line_thin.setRange(0.05, 2.0)
        dwg_layout.addRow("Thin line weight:", self.spin_line_thin)
        
        self.spin_line_medium = QDoubleSpinBox()
        self.spin_line_medium.setSuffix(" mm")
        self.spin_line_medium.setDecimals(2)
        self.spin_line_medium.setRange(0.05, 2.0)
        dwg_layout.addRow("Medium line weight:", self.spin_line_medium)
        
        self.spin_line_thick = QDoubleSpinBox()
        self.spin_line_thick.setSuffix(" mm")
        self.spin_line_thick.setDecimals(2)
        self.spin_line_thick.setRange(0.05, 2.0)
        dwg_layout.addRow("Thick line weight:", self.spin_line_thick)
        
        self.edit_font = QLineEdit()
        dwg_layout.addRow("Font family:", self.edit_font)
        
        self.spin_font_size = QDoubleSpinBox()
        self.spin_font_size.setSuffix(" mm")
        self.spin_font_size.setRange(1, 20)
        dwg_layout.addRow("Font size:", self.spin_font_size)
        
        # AI tab
        ai = QWidget()
        ai_layout = QFormLayout(ai)
        tabs.addTab(ai, "AI")
        
        self.cmb_ai_provider = QComboBox()
        self.cmb_ai_provider.addItems(["Mock (Offline)", "Mistral", "NVIDIA", "Local Ollama"])
        ai_layout.addRow("Default provider:", self.cmb_ai_provider)
        
        self.spin_ai_timeout = QSpinBox()
        self.spin_ai_timeout.setSuffix(" seconds")
        self.spin_ai_timeout.setRange(5, 300)
        ai_layout.addRow("Request timeout:", self.spin_ai_timeout)
        
        self.spin_ai_retries = QSpinBox()
        self.spin_ai_retries.setRange(0, 10)
        ai_layout.addRow("Max retries:", self.spin_ai_retries)
        
        self.chk_ai_logging = QCheckBox("Enable AI request logging")
        ai_layout.addRow(self.chk_ai_logging)
        
        self.chk_ai_redact = QCheckBox("Redact secrets in logs")
        ai_layout.addRow(self.chk_ai_redact)
        
        # Security tab
        security = QWidget()
        sec_layout = QFormLayout(security)
        tabs.addTab(security, "Security")
        
        self.spin_max_file = QSpinBox()
        self.spin_max_file.setSuffix(" MB")
        self.spin_max_file.setRange(1, 2000)
        sec_layout.addRow("Max file size:", self.spin_max_file)
        
        self.chk_path_validation = QCheckBox("Enable path validation")
        sec_layout.addRow(self.chk_path_validation)
        
        self.edit_temp_dir = QLineEdit()
        btn_temp_browse = QPushButton("Browse")
        btn_temp_browse.clicked.connect(lambda: self._browse_dir(self.edit_temp_dir))
        temp_layout = QHBoxLayout()
        temp_layout.addWidget(self.edit_temp_dir)
        temp_layout.addWidget(btn_temp_browse)
        sec_layout.addRow("Temp directory:", temp_layout)
        
        # Backup tab
        backup = QWidget()
        bkp_layout = QFormLayout(backup)
        tabs.addTab(backup, "Backup")
        
        self.spin_backup_interval = QSpinBox()
        self.spin_backup_interval.setSuffix(" hours")
        self.spin_backup_interval.setRange(1, 168)
        bkp_layout.addRow("Auto-backup interval:", self.spin_backup_interval)
        
        self.spin_max_backups = QSpinBox()
        self.spin_max_backups.setRange(1, 100)
        bkp_layout.addRow("Max backups:", self.spin_max_backups)
        
        self.chk_verify_backup = QCheckBox("Verify on create")
        bkp_layout.addRow(self.chk_verify_backup)
        
        self.spin_compression = QSpinBox()
        self.spin_compression.setRange(0, 9)
        bkp_layout.addRow("Compression level:", self.spin_compression)
        
        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self.btn_reset = QPushButton("Reset to Defaults")
        self.btn_reset.clicked.connect(self._reset_defaults)
        btn_layout.addWidget(self.btn_reset)
        
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)
        
        self.btn_ok = QPushButton("OK")
        self.btn_ok.clicked.connect(self._on_ok)
        btn_layout.addWidget(self.btn_ok)
        
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addLayout(btn_layout)
    
    def _load_settings(self) -> None:
        """Load settings into UI."""
        # General
        self.edit_theme.setCurrentText(self.settings.ui.theme)
        self.edit_language.setCurrentText(self.settings.ui.language)
        self.chk_autosave.setChecked(self.settings.ui.auto_save_interval_seconds > 0)
        self.spin_autosave.setValue(self.settings.ui.auto_save_interval_seconds)
        self.chk_grid.setChecked(self.settings.ui.show_grid)
        self.spin_grid.setValue(self.settings.ui.grid_snap_mm)
        
        # Solver
        self.spin_timeout.setValue(self.settings.solver.timeout_seconds)
        self.spin_max_candidates.setValue(self.settings.solver.max_candidates)
        self.chk_incremental.setChecked(self.settings.solver.enable_incremental)
        self.spin_seed.setValue(self.settings.solver.deterministic_seed)
        
        # FreeCAD
        self.edit_fc_path.setText(self.settings.freecad.executable_path)
        self.spin_fc_timeout.setValue(self.settings.freecad.command_timeout_seconds)
        self.spin_fc_heartbeat.setValue(self.settings.freecad.heartbeat_interval_seconds)
        self.spin_fc_restarts.setValue(self.settings.freecad.max_restarts)
        self.chk_fc_headless.setChecked(self.settings.freecad.use_headless)
        
        # Drawing
        self.cmb_default_scale.setCurrentText(f"1:{self.settings.drawing.default_scale}")
        self.spin_line_thin.setValue(self.settings.drawing.line_weight_thin)
        self.spin_line_medium.setValue(self.settings.drawing.line_weight_medium)
        self.spin_line_thick.setValue(self.settings.drawing.line_weight_thick)
        self.edit_font.setText(self.settings.drawing.font_family)
        self.spin_font_size.setValue(self.settings.drawing.font_size_mm)
        
        # AI
        self.cmb_ai_provider.setCurrentText(self.settings.ai.default_provider)
        self.spin_ai_timeout.setValue(self.settings.ai.request_timeout_seconds)
        self.spin_ai_retries.setValue(self.settings.ai.max_retries)
        self.chk_ai_logging.setChecked(self.settings.ai.enable_logging)
        self.chk_ai_redact.setChecked(self.settings.ai.redact_secrets)
        
        # Security
        self.spin_max_file.setValue(self.settings.security.max_file_size_mb)
        self.chk_path_validation.setChecked(self.settings.security.enable_path_validation)
        self.edit_temp_dir.setText(self.settings.security.temp_dir or "")
        
        # Backup
        self.spin_backup_interval.setValue(self.settings.backup.auto_backup_interval_hours)
        self.spin_max_backups.setValue(self.settings.backup.max_backups)
        self.chk_verify_backup.setChecked(self.settings.backup.verify_on_create)
        self.spin_compression.setValue(self.settings.backup.compression_level)
    
    def _browse(self, line_edit: QLineEdit) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Executable")
        if file_path:
            line_edit.setText(file_path)
    
    def _browse_dir(self, line_edit: QLineEdit) -> None:
        dir_path = QFileDialog.getExistingDirectory(self, "Select Directory")
        if dir_path:
            line_edit.setText(dir_path)
    
    def _on_ok(self) -> None:
        """Save settings and close."""
        # General
        self.settings.ui.theme = self.edit_theme.currentText()
        self.settings.ui.language = self.edit_language.currentText()
        self.settings.ui.auto_save_interval_seconds = self.spin_autosave.value() if self.chk_autosave.isChecked() else 0
        self.settings.ui.show_grid = self.chk_grid.isChecked()
        self.settings.ui.grid_snap_mm = self.spin_grid.value()
        
        # Solver
        self.settings.solver.timeout_seconds = self.spin_timeout.value()
        self.settings.solver.max_candidates = self.spin_max_candidates.value()
        self.settings.solver.enable_incremental = self.chk_incremental.isChecked()
        self.settings.solver.deterministic_seed = self.spin_seed.value()
        
        # FreeCAD
        self.settings.freecad.executable_path = self.edit_fc_path.text()
        self.settings.freecad.command_timeout_seconds = self.spin_fc_timeout.value()
        self.settings.freecad.heartbeat_interval_seconds = self.spin_fc_heartbeat.value()
        self.settings.freecad.max_restarts = self.spin_fc_restarts.value()
        self.settings.freecad.use_headless = self.chk_fc_headless.isChecked()
        
        # Drawing
        scale_text = self.cmb_default_scale.currentText()
        self.settings.drawing.default_scale = int(scale_text.split(":")[1])
        self.settings.drawing.line_weight_thin = self.spin_line_thin.value()
        self.settings.drawing.line_weight_medium = self.spin_line_medium.value()
        self.settings.drawing.line_weight_thick = self.spin_line_thick.value()
        self.settings.drawing.font_family = self.edit_font.text()
        self.settings.drawing.font_size_mm = self.spin_font_size.value()
        
        # AI
        self.settings.ai.default_provider = self.cmb_ai_provider.currentText()
        self.settings.ai.request_timeout_seconds = self.spin_ai_timeout.value()
        self.settings.ai.max_retries = self.spin_ai_retries.value()
        self.settings.ai.enable_logging = self.chk_ai_logging.isChecked()
        self.settings.ai.redact_secrets = self.chk_ai_redact.isChecked()
        
        # Security
        self.settings.security.max_file_size_mb = self.spin_max_file.value()
        self.settings.security.enable_path_validation = self.chk_path_validation.isChecked()
        self.settings.security.temp_dir = self.edit_temp_dir.text() or None
        
        # Backup
        self.settings.backup.auto_backup_interval_hours = self.spin_backup_interval.value()
        self.settings.backup.max_backups = self.spin_max_backups.value()
        self.settings.backup.verify_on_create = self.chk_verify_backup.isChecked()
        self.settings.backup.compression_level = self.spin_compression.value()
        
        # Save to file
        self.settings.save()
        
        self.accept()
    
    def _reset_defaults(self) -> None:
        if QMessageBox.question(self, "Reset", "Reset all settings to defaults?") == QMessageBox.Yes:
            self.settings.reset_to_defaults()
            self._load_settings()
    
    def get_settings(self) -> Settings:
        return self.settings