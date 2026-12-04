"""AI Architect - Main entry point."""

from __future__ import annotations

import sys
import os
from pathlib import Path

# Add src to path for development
src_path = Path(__file__).parent.parent
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from ai_architect.ui.main_window import MainWindow
from ai_architect.config.settings import Settings, get_settings_path


def main() -> int:
    """Main entry point."""
    # Enable high DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    
    app = QApplication(sys.argv)
    app.setApplicationName("AI Architect")
    app.setOrganizationName("AIArchitect")
    app.setApplicationVersion("0.1.0")
    
    # Load settings
    settings = Settings.load()
    
    # Apply theme
    if settings.ui.theme == "dark":
        app.setStyleSheet("""
            QMainWindow { background-color: #2b2b2b; color: #ffffff; }
            QWidget { background-color: #2b2b2b; color: #ffffff; }
            QDockWidget { background-color: #333333; }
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
            QComboBox { background-color: #333333; color: #ffffff; }
            QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox { 
                background-color: #333333; color: #ffffff; border: 1px solid #555;
            }
            QPushButton { background-color: #333333; color: #ffffff; border: 1px solid #555; padding: 4px 8px; }
            QPushButton:hover { background-color: #444444; }
            QGroupBox { border: 1px solid #555; margin-top: 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; }
        """)
    
    # Create and show main window
    window = MainWindow()
    window.show()
    
    # Run application
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())