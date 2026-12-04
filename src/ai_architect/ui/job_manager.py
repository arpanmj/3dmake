"""Background Job Manager Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QLabel, QPushButton, QComboBox, QHeaderView, QProgressBar,
    QMenu, QMessageBox
)
from PySide6.QtCore import Qt, Signal, Slot, QTimer


class JobManagerPanel(QWidget):
    """Background job manager panel."""
    
    jobCancelled = Signal(str)  # job_id
    
    def __init__(self):
        super().__init__()
        
        self.db_manager: Any = None
        self._setup_ui()
        self._setup_timer()
    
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
        self.filter_combo.addItems(["All", "Running", "Pending", "Completed", "Failed", "Cancelled"])
        self.filter_combo.currentTextChanged.connect(self._filter_changed)
        toolbar.addWidget(self.filter_combo)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Job ID", "Type", "Status", "Progress", "Message", "Created", "Actions"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)
        
        # Status summary
        self.status_label = QLabel("No jobs")
        layout.addWidget(self.status_label)
    
    def set_database(self, db_manager: Any) -> None:
        """Set database manager."""
        self.db_manager = db_manager
        self._refresh()
        self.timer.start(5000)  # Auto-refresh every 5 seconds
    
    def _setup_timer(self) -> None:
        self.timer = QTimer()
        self.timer.timeout.connect(self._refresh)
    
    def _refresh(self) -> None:
        """Refresh job list."""
        if not self.db_manager:
            return
        
        with self.db_manager.read_only() as conn:
            cursor = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100"
            )
            jobs = [dict(row) for row in cursor.fetchall()]
        
        self.table.setRowCount(len(jobs))
        
        running = pending = completed = failed = cancelled = 0
        
        for row, job in enumerate(jobs):
            self.table.setItem(row, 0, QTableWidgetItem(job["id"][:12] + "..."))
            self.table.setItem(row, 1, QTableWidgetItem(job["job_type"]))
            
            status_item = QTableWidgetItem(job["status"])
            if job["status"] == "running":
                status_item.setBackground(Qt.yellow)
                running += 1
            elif job["status"] == "pending":
                status_item.setBackground(Qt.blue)
                pending += 1
            elif job["status"] == "completed":
                status_item.setBackground(Qt.green)
                completed += 1
            elif job["status"] == "failed":
                status_item.setBackground(Qt.red)
                failed += 1
            elif job["status"] == "cancelled":
                status_item.setBackground(Qt.gray)
                cancelled += 1
            self.table.setItem(row, 2, status_item)
            
            # Progress
            progress = job["progress"] or 0
            progress_item = QTableWidgetItem(f"{progress:.0f}%")
            self.table.setItem(row, 3, progress_item)
            
            self.table.setItem(row, 4, QTableWidgetItem(job["message"] or ""))
            self.table.setItem(row, 5, QTableWidgetItem(job["created_at"]))
            
            # Actions
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(4, 2, 4, 2)
            
            if job["status"] in ["running", "pending"]:
                btn_cancel = QPushButton("Cancel")
                btn_cancel.clicked.connect(lambda _, j=job: self._cancel_job(j))
                btn_layout.addWidget(btn_cancel)
            
            btn_view = QPushButton("View")
            btn_view.clicked.connect(lambda _, j=job: self._view_job(j))
            btn_layout.addWidget(btn_view)
            
            self.table.setCellWidget(row, 6, btn_widget)
            
            # Store job data
            self.table.item(row, 0).setData(Qt.UserRole, job)
        
        # Update status
        self.status_label.setText(f"Running: {running} | Pending: {pending} | Completed: {completed} | Failed: {failed} | Cancelled: {cancelled}")
        self._filter_changed(self.filter_combo.currentText())
    
    def _filter_changed(self, status: str) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 2)
            if item:
                if status == "All" or item.text() == status:
                    self.table.setRowHidden(row, False)
                else:
                    self.table.setRowHidden(row, True)
    
    def _cancel_job(self, job: dict) -> None:
        """Cancel a job."""
        if QMessageBox.question(self, "Cancel Job", f"Cancel job {job['id'][:8]}?") == QMessageBox.Yes:
            self.jobCancelled.emit(job["id"])
    
    def _view_job(self, job: dict) -> None:
        """View job details."""
        details = f"""
        <b>Job ID:</b> {job['id']}<br>
        <b>Type:</b> {job['job_type']}<br>
        <b>Status:</b> {job['status']}<br>
        <b>Progress:</b> {job['progress'] or 0:.1f}%<br>
        <b>Message:</b> {job['message'] or 'None'}<br>
        <b>Error:</b> {job['error'] or 'None'}<br>
        <b>Created:</b> {job['created_at']}<br>
        <b>Started:</b> {job['started_at'] or 'Not started'}<br>
        <b>Completed:</b> {job['completed_at'] or 'Not completed'}
        """
        QMessageBox.information(self, "Job Details", details)