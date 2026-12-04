"""Security input validators."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from dataclasses import dataclass, field

from ..config.settings import get_security_settings


@dataclass
class ValidationResult:
    """Result of security validation."""
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sanitized: Any = None


class PathValidator:
    """Validates and sanitizes file paths."""
    
    def __init__(self, allowed_roots: list[Path] | None = None):
        self.allowed_roots = [r.resolve() for r in allowed_roots] if allowed_roots else []
        self.settings = get_security_settings()
    
    def add_allowed_root(self, root: Path) -> None:
        self.allowed_roots.append(root.resolve())
    
    def validate(self, path: Path | str, must_exist: bool = False) -> ValidationResult:
        """Validate a file path."""
        path = Path(path)
        errors = []
        warnings = []
        
        # Check for path traversal
        try:
            resolved = path.resolve()
        except Exception as e:
            errors.append(f"Cannot resolve path: {e}")
            return ValidationResult(valid=False, errors=errors)
        
        # Check against allowed roots
        if self.allowed_roots:
            allowed = False
            for root in self.allowed_roots:
                try:
                    resolved.relative_to(root)
                    allowed = True
                    break
                except ValueError:
                    continue
            if not allowed:
                errors.append(f"Path outside allowed roots: {resolved}")
        
        # Check for symlinks
        if path.is_symlink():
            errors.append("Symlinks not allowed")
        
        # Check existence
        if must_exist and not resolved.exists():
            errors.append(f"Path does not exist: {resolved}")
        
        # Check file size if exists
        if resolved.exists() and resolved.is_file():
            size_mb = resolved.stat().st_size / (1024 * 1024)
            if size_mb > self.settings.max_file_size_mb:
                errors.append(f"File too large: {size_mb:.1f}MB > {self.settings.max_file_size_mb}MB")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized=resolved if len(errors) == 0 else None,
        )
    
    def validate_import_path(self, path: Path | str) -> ValidationResult:
        """Validate path for import operations."""
        result = self.validate(path, must_exist=True)
        
        if result.valid:
            # Check extension
            ext = result.sanitized.suffix.lower()
            if ext not in self.settings.allowed_import_extensions:
                result.errors.append(f"File extension not allowed: {ext}")
                result.valid = False
        
        return result
    
    def validate_export_path(self, path: Path | str) -> ValidationResult:
        """Validate path for export operations."""
        result = self.validate(path, must_exist=False)
        
        if result.valid:
            # Check extension
            ext = result.sanitized.suffix.lower()
            if ext not in self.settings.allowed_export_extensions:
                result.errors.append(f"File extension not allowed for export: {ext}")
                result.valid = False
            
            # Ensure parent directory exists
            parent = result.sanitized.parent
            if not parent.exists():
                result.warnings.append(f"Parent directory does not exist: {parent}")
        
        return result


class FileContentValidator:
    """Validates file content for security issues."""
    
    # Maximum file sizes per type (bytes)
    MAX_SIZES = {
        ".json": 50 * 1024 * 1024,      # 50 MB
        ".sqlite": 500 * 1024 * 1024,   # 500 MB
        ".fcstd": 200 * 1024 * 1024,    # 200 MB
        ".gltf": 100 * 1024 * 1024,     # 100 MB
        ".glb": 100 * 1024 * 1024,
        ".obj": 100 * 1024 * 1024,
        ".step": 100 * 1024 * 1024,
        ".stp": 100 * 1024 * 1024,
        ".pdf": 50 * 1024 * 1024,
        ".dxf": 50 * 1024 * 1024,
        ".png": 20 * 1024 * 1024,
        ".jpg": 20 * 1024 * 1024,
    }
    
    def __init__(self):
        pass
    
    def validate_json(self, content: str) -> ValidationResult:
        """Validate JSON content."""
        errors = []
        warnings = []
        
        # Check size
        size = len(content.encode('utf-8'))
        if size > self.MAX_SIZES.get(".json", 50 * 1024 * 1024):
            errors.append(f"JSON too large: {size} bytes")
        
        # Parse JSON
        try:
            import json
            data = json.loads(content)
        except json.JSONDecodeError as e:
            errors.append(f"Invalid JSON: {e}")
            return ValidationResult(valid=False, errors=errors)
        
        # Check for dangerous patterns
        content_lower = content.lower()
        if "__import__" in content or "eval(" in content or "exec(" in content:
            warnings.append("Potential code execution in JSON")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized=data if len(errors) == 0 else None,
        )
    
    def validate_sqlite(self, filepath: Path) -> ValidationResult:
        """Validate SQLite database file."""
        errors = []
        warnings = []
        
        if not filepath.exists():
            errors.append("Database file not found")
            return ValidationResult(valid=False, errors=errors)
        
        # Check size
        size = filepath.stat().st_size
        if size > self.MAX_SIZES.get(".sqlite", 500 * 1024 * 1024):
            errors.append(f"Database too large: {size} bytes")
        
        # Basic SQLite validation
        try:
            import sqlite3
            conn = sqlite3.connect(f"file:{filepath}?mode=ro", uri=True)
            cursor = conn.execute("PRAGMA integrity_check")
            result = cursor.fetchone()
            if result[0] != "ok":
                errors.append(f"Database integrity check failed: {result[0]}")
            conn.close()
        except Exception as e:
            errors.append(f"Cannot open database: {e}")
        
        return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings)


class IPCValidator:
    """Validates IPC messages."""
    
    # Maximum message size
    MAX_MESSAGE_SIZE = 10 * 1024 * 1024  # 10 MB
    
    # Allowed methods
    ALLOWED_METHODS = {
        "health_check",
        "create_document",
        "create_building",
        "save_document",
        "close_document",
        "open_document",
        "verify_geometry",
        "verify_cas",
        "extract_geometry",
        "verify_mapping",
        "create_wall",
        "create_door",
        "create_window",
        "create_slab",
        "create_roof",
        "create_stair",
        "get_geometry",
    }
    
    def validate_request(self, message: dict) -> ValidationResult:
        """Validate JSON-RPC request."""
        errors = []
        warnings = []
        
        # Check size
        import json
        size = len(json.dumps(message).encode('utf-8'))
        if size > self.MAX_MESSAGE_SIZE:
            errors.append(f"Message too large: {size} bytes")
        
        # Validate structure
        if "method" not in message:
            errors.append("Missing 'method' field")
        elif message["method"] not in self.ALLOWED_METHODS:
            errors.append(f"Method not allowed: {message.get('method')}")
        
        if "id" not in message:
            warnings.append("Missing request ID")
        
        # Validate params
        if "params" in message and not isinstance(message["params"], dict):
            errors.append("Params must be object")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized=message if len(errors) == 0 else None,
        )
    
    def validate_response(self, message: dict) -> ValidationResult:
        """Validate JSON-RPC response."""
        errors = []
        
        if "id" not in message:
            errors.append("Missing response ID")
        
        if "result" not in message and "error" not in message:
            errors.append("Response must have either 'result' or 'error'")
        
        if "error" in message:
            error = message["error"]
            if not isinstance(error, dict) or "code" not in error or "message" not in error:
                errors.append("Invalid error object")
        
        return ValidationResult(valid=len(errors) == 0, errors=errors)


class InputSanitizer:
    """Sanitizes user inputs."""
    
    # Patterns to remove/reject
    DANGEROUS_PATTERNS = [
        r"<script",
        r"javascript:",
        r"on\w+\s*=",
        r"eval\s*\(",
        r"exec\s*\(",
        r"__import__",
        r"subprocess",
        r"os\.system",
        r"__builtins__",
    ]
    
    def __init__(self):
        self.compiled = [re.compile(p, re.IGNORECASE) for p in self.DANGEROUS_PATTERNS]
    
    def sanitize_string(self, text: str) -> ValidationResult:
        """Sanitize string input."""
        errors = []
        warnings = []
        
        for pattern in self.compiled:
            if pattern.search(text):
                errors.append(f"Dangerous pattern detected: {pattern.pattern}")
        
        # Limit length
        if len(text) > 100000:
            errors.append("Input too long")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized=text if len(errors) == 0 else None,
        )
    
    def sanitize_filename(self, filename: str) -> ValidationResult:
        """Sanitize filename."""
        errors = []
        warnings = []
        
        # Check for path traversal
        if ".." in filename or "/" in filename or "\\" in filename:
            errors.append("Path traversal in filename")
        
        # Check for reserved names (Windows)
        reserved = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4",
                    "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2",
                    "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}
        name = filename.split(".")[0].upper()
        if name in reserved:
            errors.append(f"Reserved filename: {filename}")
        
        # Check length
        if len(filename) > 255:
            errors.append("Filename too long")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized=filename if len(errors) == 0 else None,
        )


def create_path_validator(allowed_roots: list[Path] | None = None) -> PathValidator:
    return PathValidator(allowed_roots)


def create_content_validator() -> FileContentValidator:
    return FileContentValidator()


def create_ipc_validator() -> IPCValidator:
    return IPCValidator()


def create_input_sanitizer() -> InputSanitizer:
    return InputSanitizer()