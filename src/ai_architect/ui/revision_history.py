"""Revision History Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QLabel, QPushButton, QComboBox, QHeaderView, QMenu,
    QMessageBox, QDialog, QFormLayout, QLineEdit, QTextEdit
)
from PySide6.QtCore import Qt, Signal, Slot


class RevisionHistoryPanel(QWidget):
    """Revision history panel."""
    
    revisionSelected = Signal(str)  # revision_id
    approvalRequested = Signal(str, str)  # revision_id, policy_id
    
    def __init__(self):
        super().__init__()
        
        self.project_id: str | None = None
        self.db_manager: Any = None
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Toolbar
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self._refresh)
        toolbar.addWidget(self.btn_refresh)
        
        toolbar.addStretch()
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All", "Draft", "Validated", "Approved", "Published", "Rejected"])
        self.filter_combo.currentTextChanged.connect(self._filter_changed)
        toolbar.addWidget(self.filter_combo)
        
        self.btn_new_revision = QPushButton("New Revision")
        self.btn_new_revision.clicked.connect(self._new_revision)
        toolbar.addWidget(self.btn_new_revision)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Revision", "Status", "Parent", "Created", "Approved", "Approved By", "Actions"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.table)
        
        # Details
        self.details = QLabel("Select a revision to see details")
        self.details.setAlignment(Qt.AlignCenter)
        self.details.setStyleSheet("color: #888; padding: 20px;")
        layout.addWidget(self.details)
    
    def set_project(self, project_id: str, db_manager: Any) -> None:
        """Set current project."""
        self.project_id = project_id
        self.db_manager = db_manager
        self._refresh()
    
    def _refresh(self) -> None:
        """Refresh revision list."""
        if not self.project_id or not self.db_manager:
            return
        
        from ..persistence.repository import RevisionRepository
        rev_repo = RevisionRepository(self.db_manager)
        revisions = rev_repo.list_revisions(self.project_id)
        
        self.table.setRowCount(len(revisions))
        
        for row, rev in enumerate(revisions):
            self.table.setItem(row, 0, QTableWidgetItem(rev["id"][:12] + "..."))
            self.table.setItem(row, 1, QTableWidgetItem(rev["status"]))
            self.table.setItem(row, 2, QTableWidgetItem(rev["parent_revision_id"][:12] + "..." if rev["parent_revision_id"] else "—"))
            self.table.setItem(row, 3, QTableWidgetItem(rev["created_at"]))
            self.table.setItem(row, 4, QTableWidgetItem(rev["approved_at"] or "—"))
            self.table.setItem(row, 5, QTableWidgetItem(rev["approved_by"] or "—"))
            
            # Actions button
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(4, 2, 4, 2)
            
            btn_view = QPushButton("View")
            btn_view.clicked.connect(lambda _, r=rev: self._view_revision(r))
            btn_layout.addWidget(btn_view)
            
            if rev["status"] in ["draft", "validated"]:
                btn_approve = QPushButton("Approve")
                btn_approve.clicked.connect(lambda _, r=rev: self._request_approval(r))
                btn_layout.addWidget(btn_approve)
            
            self.table.setCellWidget(row, 6, btn_widget)
            
            # Store revision data
            self.table.item(row, 0).setData(Qt.UserRole, rev)
        
        self._filter_changed(self.filter_combo.currentText())
    
    def _filter_changed(self, status: str) -> None:
        """Filter rows by status."""
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 1)
            if item:
                if status == "All" or item.text() == status:
                    self.table.setRowHidden(row, False)
                else:
                    self.table.setRowHidden(row, True)
    
    def _show_context_menu(self, pos) -> None:
        """Show context menu."""
        item = self.table.itemAt(pos)
        if not item:
            return
        
        menu = QMenu(self)
        
        action_view = menu.addAction("View Details")
        action_view.triggered.connect(lambda: self._view_revision(item.data(Qt.UserRole)))
        
        rev_data = item.data(Qt.UserRole)
        if rev_data and rev_data["status"] in ["draft", "validated"]:
            action_approve = menu.addAction("Request Approval")
            action_approve.triggered.connect(lambda: self._request_approval(rev_data))
        
        action_compare = menu.addAction("Compare with Parent")
        action_compare.triggered.connect(lambda: self._compare_revision(rev_data))
        
        menu.exec(self.table.viewport().mapToGlobal(pos))
    
    def _view_revision(self, rev: dict) -> None:
        """Show revision details."""
        self.details.setText(f"""
        <b>Revision:</b> {rev['id']}<br>
        <b>Status:</b> {rev['status']}<br>
        <b>Parent:</b> {rev['parent_revision_id'] or 'None'}<br>
        <b>Created:</b> {rev['created_at']}<br>
        <b>Approved:</b> {rev['approved_at'] or 'Not approved'}<br>
        <b>Approved By:</b> {rev['approved_by'] or 'N/A'}<br>
        <b>CAS Hash:</b> {rev['cas_hash'][:16]}...<br>
        <b>CGS Hash:</b> {rev['cgs_hash'][:16] if rev['cgs_hash'] else 'None'}...
        """)
        self.revisionSelected.emit(rev['id'])
    
    def _request_approval(self, rev: dict) -> None:
        """Request approval for revision."""
        policy, ok = QInputDialog.getItem(self, "Approval Policy", "Select policy:", 
                                          ["Standard", "Professional Review"], 0, False)
        if ok:
            self.approvalRequested.emit(rev['id'], policy.lower().replace(" ", "_"))
    
    def _compare_revision(self, rev: dict) -> None:
        """Compare revision with parent."""
        QMessageBox.information(self, "Compare", "Revision comparison not yet implemented")
    
    def _new_revision(self) -> None:
        """Create new revision from current state."""
        QMessageBox.information(self, "New Revision", "New revision creation not yet implemented")