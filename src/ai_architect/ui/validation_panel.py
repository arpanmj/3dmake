"""Validation Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem,
    QLabel, QPushButton, QComboBox, QProgressBar, QSplitter,
    QTextEdit, QCheckBox, QGroupBox, QFormLayout
)
from PySide6.QtCore import Qt, Signal, Slot


class ValidationPanel(QWidget):
    """Validation results panel."""
    
    validationRequested = Signal()
    fixRequested = Signal(str)  # rule_id
    
    def __init__(self):
        super().__init__()
        
        self.current_report: Any = None
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Toolbar
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        
        self.btn_validate = QPushButton("Validate")
        self.btn_validate.clicked.connect(self.validationRequested.emit)
        toolbar.addWidget(self.btn_validate)
        
        self.btn_auto_fix = QPushButton("Auto-Fix")
        self.btn_auto_fix.setEnabled(False)
        toolbar.addWidget(self.btn_auto_fix)
        
        toolbar.addStretch()
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All", "Errors", "Warnings", "Reviews", "Passed"])
        self.filter_combo.currentTextChanged.connect(self._filter_changed)
        toolbar.addWidget(self.filter_combo)
        
        # Progress
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        
        # Summary
        summary_group = QGroupBox("Summary")
        summary_layout = QFormLayout(summary_group)
        layout.addWidget(summary_group)
        
        self.lbl_total = QLabel("0")
        summary_layout.addRow("Total Checks:", self.lbl_total)
        
        self.lbl_passed = QLabel("0")
        self.lbl_passed.setStyleSheet("color: green;")
        summary_layout.addRow("Passed:", self.lbl_passed)
        
        self.lbl_warnings = QLabel("0")
        self.lbl_warnings.setStyleSheet("color: orange;")
        summary_layout.addRow("Warnings:", self.lbl_warnings)
        
        self.lbl_errors = QLabel("0")
        self.lbl_errors.setStyleSheet("color: red;")
        summary_layout.addRow("Errors:", self.lbl_errors)
        
        self.lbl_reviews = QLabel("0")
        self.lbl_reviews.setStyleSheet("color: blue;")
        summary_layout.addRow("Reviews:", self.lbl_reviews)
        
        # Results tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Rule", "Status", "Message", "Severity"])
        self.tree.setColumnWidth(0, 200)
        self.tree.setColumnWidth(1, 80)
        self.tree.setColumnWidth(2, 400)
        self.tree.setColumnWidth(3, 80)
        layout.addWidget(self.tree)
        
        # Details
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(150)
        layout.addWidget(self.details)
        
        # Connect selection
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
    
    def set_report(self, report: Any) -> None:
        """Set validation report."""
        self.current_report = report
        self._populate_tree(report)
        self._update_summary(report)
    
    def _populate_tree(self, report: Any) -> None:
        self.tree.clear()
        
        if not report or not hasattr(report, 'results'):
            return
        
        for result in report.results:
            item = QTreeWidgetItem([
                result.rule_id,
                result.status.value.upper(),
                result.message,
                str(result.severity),
            ])
            
            # Color by status
            if result.status.value == "error":
                item.setBackground(1, Qt.red)
            elif result.status.value == "warning":
                item.setBackground(1, Qt.yellow)
            elif result.status.value == "review":
                item.setBackground(1, Qt.blue)
            elif result.status.value == "pass":
                item.setBackground(1, Qt.green)
            
            item.setData(0, Qt.UserRole, result)
            self.tree.addTopLevelItem(item)
    
    def _update_summary(self, report: Any) -> None:
        if not report or not hasattr(report, 'summary'):
            return
        
        self.lbl_total.setText(str(sum(report.summary.values())))
        self.lbl_passed.setText(str(report.summary.get("pass", 0)))
        self.lbl_warnings.setText(str(report.summary.get("warning", 0)))
        self.lbl_errors.setText(str(report.summary.get("error", 0)))
        self.lbl_reviews.setText(str(report.summary.get("review", 0)))
    
    def _filter_changed(self, filter_text: str) -> None:
        """Filter tree by status."""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            status = item.text(1).lower()
            
            if filter_text == "All":
                item.setHidden(False)
            else:
                item.setHidden(status != filter_text.lower())
    
    def _on_selection_changed(self) -> None:
        """Show details for selected item."""
        items = self.tree.selectedItems()
        if not items:
            self.details.clear()
            return
        
        result = items[0].data(0, Qt.UserRole)
        if result and hasattr(result, 'evidence') and result.evidence:
            self.details.setPlainText(str(result.evidence))
        else:
            self.details.setPlainText(result.message if result else "")
    
    def start_validation(self) -> None:
        """Start validation."""
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)  # Indeterminate
        self.btn_validate.setEnabled(False)
    
    def finish_validation(self) -> None:
        """Finish validation."""
        self.progress.setVisible(False)
        self.btn_validate.setEnabled(True)