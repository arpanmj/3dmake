"""Threat model and security architecture."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from enum import Enum


class ThreatCategory(str, Enum):
    """STRIDE threat categories."""
    SPOOFING = "spoofing"
    TAMPERING = "tampering"
    REPUDIATION = "repudiation"
    INFORMATION_DISCLOSURE = "information_disclosure"
    DENIAL_OF_SERVICE = "denial_of_service"
    ELEVATION_OF_PRIVILEGE = "elevation_of_privilege"


class AssetType(str, Enum):
    """Asset types in the system."""
    PROJECT_FILE = "project_file"
    DATABASE = "database"
    CAD_FILE = "cad_file"
    ASSET_FILE = "asset_file"
    CREDENTIALS = "credentials"
    AI_REQUEST = "ai_request"
    IPC_CHANNEL = "ipc_channel"
    TEMP_FILE = "temp_file"
    BACKUP = "backup"


@dataclass
class Threat:
    """Single threat."""
    threat_id: str
    category: ThreatCategory
    asset: AssetType
    description: str
    impact: str  # High, Medium, Low
    likelihood: str  # High, Medium, Low
    mitigation: str
    status: str = "identified"  # identified, mitigated, accepted, transferred
    references: list[str] = field(default_factory=list)


@dataclass
class SecurityControl:
    """Security control implementation."""
    control_id: str
    name: str
    description: str
    threat_ids: list[str] = field(default_factory=list)
    implementation: str = ""
    verified: bool = False


# =============================================================================
# Threat Model
# =============================================================================

THREATS = [
    # Spoofing
    Threat(
        threat_id="T001",
        category=ThreatCategory.SPOOFING,
        asset=AssetType.PROJECT_FILE,
        description="Malicious project file with crafted entity IDs to impersonate legitimate entities",
        impact="High",
        likelihood="Medium",
        mitigation="Validate all entity references, use cryptographic signatures for approved revisions",
        references=["T002", "T003"],
    ),
    Threat(
        threat_id="T002",
        category=ThreatCategory.SPOOFING,
        asset=AssetType.CREDENTIALS,
        description="API key theft from configuration files or memory",
        impact="High",
        likelihood="Medium",
        mitigation="Store credentials in OS keyring, never in project files, redact in logs",
        references=["T001"],
    ),
    Threat(
        threat_id="T003",
        category=ThreatCategory.SPOOFING,
        asset=AssetType.IPC_CHANNEL,
        description="Impersonation of FreeCAD subprocess",
        impact="High",
        likelihood="Low",
        mitigation="Use authenticated JSON-RPC, validate process identity",
        references=["T001"],
    ),
    
    # Tampering
    Threat(
        threat_id="T004",
        category=ThreatCategory.TAMPERING,
        asset=AssetType.DATABASE,
        description="SQLite database corruption or malicious modification",
        impact="High",
        likelihood="Medium",
        mitigation="WAL mode, checksums, hash verification on read, backup verification",
        references=["T005", "T006"],
    ),
    Threat(
        threat_id="T005",
        category=ThreatCategory.TAMPERING,
        asset=AssetType.CAD_FILE,
        description="Malicious FCStd file with embedded scripts or oversized objects",
        impact="High",
        likelihood="Medium",
        mitigation="Isolated FreeCAD subprocess, FCStd verification on reopen, size limits",
        references=["T004", "T007"],
    ),
    Threat(
        threat_id="T006",
        category=ThreatCategory.TAMPERING,
        asset=AssetType.ASSET_FILE,
        description="Malicious 3D asset with buffer overflow triggers",
        impact="High",
        likelihood="Medium",
        mitigation="Asset format validation, geometry bounds checking, sandboxed parsing",
        references=["T005"],
    ),
    Threat(
        threat_id="T007",
        category=ThreatCategory.TAMPERING,
        asset=AssetType.PROJECT_FILE,
        description="Modification of approved revision data",
        impact="High",
        likelihood="Low",
        mitigation="Immutable approved revisions, hash verification, audit trail",
        references=["T004"],
    ),
    
    # Repudiation
    Threat(
        threat_id="T008",
        category=ThreatCategory.REPUDIATION,
        asset=AssetType.DATABASE,
        description="User denies performing an action (edit, approval)",
        impact="Medium",
        likelihood="Medium",
        mitigation="Audit logging with tamper-evident logs, digital signatures for approvals",
    ),
    Threat(
        threat_id="T009",
        category=ThreatCategory.REPUDIATION,
        asset=AssetType.AI_REQUEST,
        description="User denies requesting AI generation",
        impact="Low",
        likelihood="Medium",
        mitigation="Request/response hashing, consent logging",
    ),
    
    # Information Disclosure
    Threat(
        threat_id="T010",
        category=ThreatCategory.INFORMATION_DISCLOSURE,
        asset=AssetType.CREDENTIALS,
        description="API keys leaked in logs, error messages, or exported files",
        impact="High",
        likelihood="Medium",
        mitigation="Credential redaction in logs, secret scanning, no credentials in project files",
    ),
    Threat(
        threat_id="T011",
        category=ThreatCategory.INFORMATION_DISCLOSURE,
        asset=AssetType.PROJECT_FILE,
        description="Sensitive project data exposed through backup or export",
        impact="Medium",
        likelihood="Low",
        mitigation="Access controls on exports, encryption for sensitive data",
    ),
    Threat(
        threat_id="T012",
        category=ThreatCategory.INFORMATION_DISCLOSURE,
        asset=AssetType.IPC_CHANNEL,
        description="FreeCAD subprocess leaks memory or data",
        impact="Medium",
        likelihood="Low",
        mitigation="Process isolation, minimal IPC surface, no shared memory",
    ),
    
    # Denial of Service
    Threat(
        threat_id="T013",
        category=ThreatCategory.DENIAL_OF_SERVICE,
        asset=AssetType.DATABASE,
        description="Database locking or corruption via malicious operations",
        impact="High",
        likelihood="Medium",
        mitigation="Transaction timeouts, connection limits, WAL mode, deadlock detection",
    ),
    Threat(
        threat_id="T014",
        category=ThreatCategory.DENIAL_OF_SERVICE,
        asset=AssetType.IPC_CHANNEL,
        description="FreeCAD subprocess hangs or crashes",
        impact="High",
        likelihood="Medium",
        mitigation="Process timeout, health checks, automatic restart, circuit breaker",
    ),
    Threat(
        threat_id="T015",
        category=ThreatCategory.DENIAL_OF_SERVICE,
        asset=AssetType.TEMP_FILE,
        description="Disk exhaustion via large temporary files or decompression bombs",
        impact="High",
        likelihood="Medium",
        mitigation="Size limits, quota enforcement, streaming processing, temp file cleanup",
    ),
    Threat(
        threat_id="T016",
        category=ThreatCategory.DENIAL_OF_SERVICE,
        asset=AssetType.ASSET_FILE,
        description="Resource exhaustion parsing malicious 3D assets",
        impact="High",
        likelihood="Medium",
        mitigation="Parsing timeouts, memory limits, geometry complexity limits",
    ),
    
    # Elevation of Privilege
    Threat(
        threat_id="T017",
        category=ThreatCategory.ELEVATION_OF_PRIVILEGE,
        asset=AssetType.IPC_CHANNEL,
        description="FreeCAD subprocess escapes sandbox and gains host access",
        impact="Critical",
        likelihood="Low",
        mitigation="Process isolation, minimal privileges, seccomp/AppArmor profiles",
    ),
    Threat(
        threat_id="T018",
        category=ThreatCategory.ELEVATION_OF_PRIVILEGE,
        asset=AssetType.PROJECT_FILE,
        description="Malicious project file exploits deserialization vulnerability",
        impact="Critical",
        likelihood="Low",
        mitigation="Safe deserialization, schema validation, no arbitrary code execution",
    ),
]


# =============================================================================
# Security Controls
# =============================================================================

CONTROLS = [
    SecurityControl(
        control_id="C001",
        name="Input Validation",
        description="Validate all external inputs against strict schemas",
        threat_ids=["T001", "T004", "T005", "T006", "T018"],
        implementation="Pydantic models for all data, JSON schema validation for IPC",
    ),
    SecurityControl(
        control_id="C002",
        name="Credential Management",
        description="Secure storage and handling of API credentials",
        threat_ids=["T002", "T010"],
        implementation="OS keyring integration, no credentials in project files, log redaction",
    ),
    SecurityControl(
        control_id="C003",
        name="Process Isolation",
        description="Isolate FreeCAD and other external processes",
        threat_ids=["T003", "T005", "T012", "T014", "T017"],
        implementation="Subprocess with restricted privileges, JSON-RPC over stdio, timeouts",
    ),
    SecurityControl(
        control_id="C004",
        name="Hash Verification",
        description="SHA-256 verification for all critical artifacts",
        threat_ids=["T001", "T004", "T007"],
        implementation="Canonical JSON + SHA-256 for CAS/CGS/artifacts, verification on load",
    ),
    SecurityControl(
        control_id="C005",
        name="Audit Logging",
        description="Tamper-evident audit trail for all user actions",
        threat_ids=["T008", "T009"],
        implementation="Append-only log with hash chaining, digital signatures for approvals",
    ),
    SecurityControl(
        control_id="C006",
        name="Log Redaction",
        description="Automatic redaction of secrets from logs",
        threat_ids=["T010"],
        implementation="Credential manager redacts API keys from all log output",
    ),
    SecurityControl(
        control_id="C007",
        name="Resource Limits",
        description="Enforce resource limits on all operations",
        threat_ids=["T013", "T014", "T015", "T016"],
        implementation="Timeouts, memory limits, file size limits, parsing complexity limits",
    ),
    SecurityControl(
        control_id="C008",
        name="Safe Deserialization",
        description="Prevent code execution during deserialization",
        threat_ids=["T018"],
        implementation="Pydantic with strict schemas, no pickle, no eval, schema validation",
    ),
    SecurityControl(
        control_id="C009",
        name="File Size Limits",
        description="Enforce maximum file sizes for all imports",
        threat_ids=["T005", "T006", "T015"],
        implementation="Configurable limits per file type, streaming validation",
    ),
    SecurityControl(
        control_id="C010",
        name="Path Validation",
        description="Prevent path traversal and symlink attacks",
        threat_ids=["T005", "T006"],
        implementation="Canonical path resolution, allowlist directories, no symlinks",
    ),
]


def get_threat_model() -> list[Threat]:
    return THREATS


def get_security_controls() -> list[SecurityControl]:
    return CONTROLS


def generate_threat_model_report() -> str:
    """Generate threat model report."""
    lines = ["# AI Architect Threat Model", ""]
    
    for threat in THREATS:
        lines.append(f"## {threat.threat_id}: {threat.description}")
        lines.append(f"- **Category**: {threat.category.value}")
        lines.append(f"- **Asset**: {threat.asset.value}")
        lines.append(f"- **Impact**: {threat.impact}")
        lines.append(f"- **Likelihood**: {threat.likelihood}")
        lines.append(f"- **Mitigation**: {threat.mitigation}")
        lines.append(f"- **Status**: {threat.status}")
        lines.append("")
    
    lines.append("# Security Controls")
    for control in CONTROLS:
        lines.append(f"## {control.control_id}: {control.name}")
        lines.append(f"- **Description**: {control.description}")
        lines.append(f"- **Threats**: {', '.join(control.threat_ids)}")
        lines.append(f"- **Implementation**: {control.implementation}")
        lines.append("")
    
    return "\n".join(lines)