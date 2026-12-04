"""AI Assistant Panel."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit,
    QPushButton, QComboBox, QLabel, QScrollArea, QSplitter,
    QProgressBar, QMessageBox
)
from PySide6.QtCore import Qt, Signal, Slot, QThread, QObject


class AIWorker(QObject):
    """Worker for AI requests."""
    
    finished = Signal(str, bool, str)  # response, success, error
    progress = Signal(int)
    
    def __init__(self, provider: Any, prompt: str):
        super().__init__()
        self.provider = provider
        self.prompt = prompt
    
    def run(self) -> None:
        try:
            self.progress.emit(10)
            # Would call provider.complete()
            # response = self.provider.complete(self.prompt, schema)
            response = "AI response placeholder"
            self.progress.emit(100)
            self.finished.emit(response, True, "")
        except Exception as e:
            self.finished.emit("", False, str(e))


class AIAssistantPanel(QWidget):
    """AI Assistant panel for natural language interaction."""
    
    def __init__(self):
        super().__init__()
        
        self.provider = None
        self.conversation_history: list[dict] = []
        self._setup_ui()
    
    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        
        # Provider selection
        provider_layout = QHBoxLayout()
        provider_layout.addWidget(QLabel("Provider:"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["Mock (Offline)", "Mistral", "NVIDIA", "Local Ollama"])
        self.provider_combo.currentTextChanged.connect(self._on_provider_changed)
        provider_layout.addWidget(self.provider_combo)
        layout.addLayout(provider_layout)
        
        # Conversation history
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        self.history.setStyleSheet("""
            QTextEdit { background-color: #1e1e1e; color: #ddd; font-family: monospace; }
        """)
        layout.addWidget(self.history)
        
        # Input area
        input_layout = QVBoxLayout()
        
        # Prompt input
        self.prompt_input = QTextEdit()
        self.prompt_input.setMaximumHeight(100)
        self.prompt_input.setPlaceholderText("Describe your building requirements...")
        input_layout.addWidget(self.prompt_input)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        self.btn_send = QPushButton("Send")
        self.btn_send.clicked.connect(self._send_prompt)
        btn_layout.addWidget(self.btn_send)
        
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self._clear_history)
        btn_layout.addWidget(self.btn_clear)
        
        btn_layout.addStretch()
        
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        btn_layout.addWidget(self.progress)
        
        input_layout.addLayout(btn_layout)
        layout.addLayout(input_layout)
        
        # Quick actions
        quick_layout = QHBoxLayout()
        quick_layout.addWidget(QLabel("Quick Actions:"))
        
        self.btn_generate = QPushButton("Generate Proposal")
        self.btn_generate.clicked.connect(self._quick_generate)
        quick_layout.addWidget(self.btn_generate)
        
        self.btn_visualize = QPushButton("Visualize")
        self.btn_visualize.clicked.connect(self._quick_visualize)
        quick_layout.addWidget(self.btn_visualize)
        
        self.btn_requirements = QPushButton("Extract Requirements")
        self.btn_requirements.clicked.connect(self._quick_requirements)
        quick_layout.addWidget(self.btn_requirements)
        
        layout.addLayout(quick_layout)
    
    def _on_provider_changed(self, name: str) -> None:
        """Handle provider change."""
        # Would create actual provider
        self._add_to_history(f"System", f"Switched to {name}")
    
    def _send_prompt(self) -> None:
        """Send prompt to AI."""
        prompt = self.prompt_input.toPlainText().strip()
        if not prompt:
            return
        
        self._add_to_history("User", prompt)
        self.prompt_input.clear()
        
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.btn_send.setEnabled(False)
        
        # Run in thread
        self.thread = QThread()
        self.worker = AIWorker(self.provider, prompt)
        self.worker.moveToThread(self.thread)
        self.worker.finished.connect(self._on_ai_response)
        self.worker.progress.connect(self.progress.setValue)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()
    
    def _on_ai_response(self, response: str, success: bool, error: str) -> None:
        self.progress.setVisible(False)
        self.btn_send.setEnabled(True)
        
        if success:
            self._add_to_history("AI", response)
        else:
            self._add_to_history("Error", f"AI request failed: {error}")
            QMessageBox.critical(self, "AI Error", error)
    
    def _add_to_history(self, sender: str, message: str) -> None:
        self.conversation_history.append({"sender": sender, "message": message})
        self.history.append(f"<b>{sender}:</b> {message}<br>")
        self.history.verticalScrollBar().setValue(self.history.verticalScrollBar().maximum())
    
    def _clear_history(self) -> None:
        self.conversation_history.clear()
        self.history.clear()
    
    def _quick_generate(self) -> None:
        self.prompt_input.setPlainText("Generate an architectural proposal for the current requirements")
        self._send_prompt()
    
    def _quick_visualize(self) -> None:
        self.prompt_input.setPlainText("Create visualization prompts for the current design")
        self._send_prompt()
    
    def _quick_requirements(self) -> None:
        self.prompt_input.setPlainText("Extract structured requirements from the current project description")
        self._send_prompt()