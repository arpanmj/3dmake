"""Process isolation utilities."""

from __future__ import annotations

import subprocess
import tempfile
import os
import signal
import resource
import shutil
from pathlib import Path
from typing import Any
from dataclasses import dataclass
from contextlib import contextmanager


@dataclass
class ResourceLimits:
    """Resource limits for isolated processes."""
    max_cpu_seconds: int = 300
    max_memory_mb: int = 2048
    max_file_size_mb: int = 500
    max_processes: int = 10
    max_open_files: int = 256


@dataclass
class IsolationResult:
    """Result of isolated execution."""
    success: bool
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    killed: bool = False
    resource_exceeded: bool = False


class ProcessIsolator:
    """Runs processes with resource limits and isolation."""
    
    def __init__(self, limits: ResourceLimits | None = None):
        self.limits = limits or ResourceLimits()
        self._temp_dirs: list[Path] = []
    
    def run(self, cmd: list[str], input_data: str | None = None,
            timeout: float | None = None, cwd: Path | None = None,
            env: dict[str, str] | None = None) -> IsolationResult:
        """Run command with isolation."""
        timeout = timeout or self.limits.max_cpu_seconds
        
        # Prepare environment
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        
        # Security: remove dangerous env vars
        for key in ["LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONPATH"]:
            run_env.pop(key, None)
        
        # Create isolated temp directory
        temp_dir = Path(tempfile.mkdtemp(prefix="ai_arc_isolated_"))
        self._temp_dirs.append(temp_dir)
        run_env["TMPDIR"] = str(temp_dir)
        run_env["TEMP"] = str(temp_dir)
        run_env["TMP"] = str(temp_dir)
        
        try:
            # Set resource limits (Unix only)
            def set_limits():
                try:
                    resource.setrlimit(resource.RLIMIT_CPU, (self.limits.max_cpu_seconds, self.limits.max_cpu_seconds))
                    resource.setrlimit(resource.RLIMIT_AS, (self.limits.max_memory_mb * 1024 * 1024, self.limits.max_memory_mb * 1024 * 1024))
                    resource.setrlimit(resource.RLIMIT_FSIZE, (self.limits.max_file_size_mb * 1024 * 1024, self.limits.max_file_size_mb * 1024 * 1024))
                    resource.setrlimit(resource.RLIMIT_NPROC, (self.limits.max_processes, self.limits.max_processes))
                    resource.setrlimit(resource.RLIMIT_NOFILE, (self.limits.max_open_files, self.limits.max_open_files))
                except Exception:
                    pass  # Limits not supported on this platform
            
            # Run process
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE if input_data else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=run_env,
                cwd=str(cwd) if cwd else None,
                preexec_fn=set_limits if hasattr(os, 'fork') else None,
                start_new_session=True,  # New process group for clean kill
            )
            
            try:
                stdout, stderr = proc.communicate(input=input_data, timeout=timeout)
                return IsolationResult(
                    success=proc.returncode == 0,
                    returncode=proc.returncode,
                    stdout=stdout or "",
                    stderr=stderr or "",
                )
            except subprocess.TimeoutExpired:
                # Kill process group
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except Exception:
                        pass
                return IsolationResult(
                    success=False,
                    returncode=None,
                    stdout="",
                    stderr="Process timed out",
                    timed_out=True,
                )
        finally:
            # Cleanup temp directory
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass
            self._temp_dirs.remove(temp_dir)
    
    def cleanup(self) -> None:
        """Clean up all temporary directories."""
        for temp_dir in self._temp_dirs:
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass
        self._temp_dirs.clear()
    
    def __enter__(self) -> "ProcessIsolator":
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.cleanup()


@contextmanager
def isolated_temp_dir(prefix: str = "ai_arc_") -> Path:
    """Create isolated temporary directory that's cleaned up on exit."""
    temp_dir = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield temp_dir
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def create_secure_temp_file(suffix: str = "", prefix: str = "ai_arc_", 
                           dir: Path | None = None) -> Path:
    """Create a secure temporary file."""
    if dir is None:
        dir = Path(tempfile.gettempdir()) / "ai_arc_secure"
        dir.mkdir(mode=0o700, exist_ok=True)
    
    fd, path = tempfile.mkstemp(suffix=suffix, prefix=prefix, dir=dir)
    os.close(fd)
    
    # Set restrictive permissions
    Path(path).chmod(0o600)
    
    return Path(path)


def sanitize_path(path: Path, allowed_root: Path) -> Path:
    """Sanitize path to prevent traversal."""
    try:
        resolved = path.resolve()
        allowed = allowed_root.resolve()
        resolved.relative_to(allowed)
        return resolved
    except Exception:
        raise ValueError(f"Path {path} not within allowed root {allowed_root}")


def drop_privileges(uid: int | None = None, gid: int | None = None) -> None:
    """Drop privileges (Unix only)."""
    if hasattr(os, 'setuid'):
        if gid is not None:
            os.setgid(gid)
        if uid is not None:
            os.setuid(uid)


def create_isolator(limits: ResourceLimits | None = None) -> ProcessIsolator:
    return ProcessIsolator(limits)