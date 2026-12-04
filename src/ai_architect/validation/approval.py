"""Approval management and policies."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from enum import Enum
from uuid import uuid4

from ..core.entities import ValidationStatus
from ..persistence.repository import ApprovalRepository
from .engine import ValidationReport
from .reporters import ValidationSummaryGenerator


class ApprovalPolicy(str, Enum):
    """Approval policy types."""
    STANDARD = "standard"           # User approval required
    PROFESSIONAL_REVIEW = "professional_review"  # Requires professional sign-off
    AUTOMATIC = "automatic"         # Auto-approve if no errors (for drafts)
    WAIVED = "waived"               # Waived by authority


class ApprovalStatus(str, Enum):
    """Approval request status."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    EXPIRED = "expired"


@dataclass
class ApprovalPolicyConfig:
    """Configuration for approval policy."""
    policy_id: str
    name: str
    description: str
    requires_professional_review: bool = False
    allowed_waivers: list[str] = field(default_factory=list)
    auto_approve_on_pass: bool = False
    expiration_days: int = 30
    required_approvers: int = 1
    approver_roles: list[str] = field(default_factory=list)


@dataclass
class ApprovalRequest:
    """Request for revision approval."""
    request_id: str = field(default_factory=lambda: str(uuid4()))
    revision_id: str = ""
    policy_id: str = ""
    requested_by: str = ""
    requested_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    status: ApprovalStatus = ApprovalStatus.PENDING
    validation_report_id: str = ""
    waiver: dict[str, Any] | None = None
    approvers: list[str] = field(default_factory=list)
    approved_by: str | None = None
    approved_at: str | None = None
    rejection_reason: str | None = None
    expires_at: str | None = None


@dataclass
class ApprovalRecord:
    """Record of an approval decision."""
    record_id: str = field(default_factory=lambda: str(uuid4()))
    revision_id: str = ""
    request_id: str = ""
    approved_by: str = ""
    approved_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    policy_id: str = ""
    cas_hash: str = ""
    cgs_hash: str | None = None
    waiver: dict[str, Any] | None = None
    validation_summary: dict[str, int] = field(default_factory=dict)


class ApprovalManager:
    """Manages approval workflows."""
    
    def __init__(self, repo: ApprovalRepository):
        self.repo = repo
        self.policies: dict[str, ApprovalPolicyConfig] = {}
        self.pending_requests: dict[str, ApprovalRequest] = {}
        self._register_default_policies()
    
    def _register_default_policies(self) -> None:
        self.policies["standard"] = ApprovalPolicyConfig(
            policy_id="standard",
            name="Standard Approval",
            description="User approval required for all revisions",
        )
        self.policies["professional"] = ApprovalPolicyConfig(
            policy_id="professional",
            name="Professional Review Required",
            description="Requires licensed professional sign-off",
            requires_professional_review=True,
            required_approvers=1,
            approver_roles=["architect", "engineer"],
        )
        self.policies["draft"] = ApprovalPolicyConfig(
            policy_id="draft",
            name="Draft Auto-Approval",
            description="Auto-approve drafts with no errors",
            auto_approve_on_pass=True,
        )
    
    def get_policy(self, policy_id: str) -> ApprovalPolicyConfig | None:
        return self.policies.get(policy_id)
    
    def create_request(self, revision_id: str, policy_id: str, 
                       requested_by: str, validation_report: ValidationReport,
                       waiver: dict | None = None) -> ApprovalRequest:
        """Create approval request."""
        policy = self.policies.get(policy_id)
        if not policy:
            raise ValueError(f"Unknown policy: {policy_id}")
        
        request = ApprovalRequest(
            revision_id=revision_id,
            policy_id=policy_id,
            requested_by=requested_by,
            validation_report_id=validation_report.report_id,
            waiver=waiver,
            expires_at=self._calculate_expiry(policy.expiration_days),
        )
        
        self.pending_requests[request.request_id] = request
        return request
    
    def _calculate_expiry(self, days: int) -> str:
        from datetime import timedelta
        expiry = datetime.utcnow() + timedelta(days=days)
        return expiry.isoformat() + "Z"
    
    def process_approval(self, request_id: str, approver: str, 
                         action: str, reason: str | None = None,
                         cas_hash: str = "", cgs_hash: str | None = None) -> ApprovalRecord:
        """Process approval decision."""
        request = self.pending_requests.get(request_id)
        if not request:
            raise ValueError(f"Request {request_id} not found")
        
        if request.status != ApprovalStatus.PENDING:
            raise ValueError(f"Request already {request.status}")
        
        policy = self.policies.get(request.policy_id)
        
        if action == "approve":
            # Check policy requirements
            if policy.requires_professional_review and not request.waiver:
                raise ValueError("Professional review required but no waiver provided")
            
            request.status = ApprovalStatus.APPROVED
            request.approved_by = approver
            request.approved_at = datetime.utcnow().isoformat() + "Z"
            
        elif action == "reject":
            request.status = ApprovalStatus.REJECTED
            request.rejection_reason = reason
            
        elif action == "request_changes":
            request.status = ApprovalStatus.CHANGES_REQUESTED
            request.rejection_reason = reason
            
        else:
            raise ValueError(f"Unknown action: {action}")
        
        # Create approval record
        record = ApprovalRecord(
            revision_id=request.revision_id,
            request_id=request.request_id,
            approved_by=approver,
            policy_id=request.policy_id,
            cas_hash=cas_hash,
            cgs_hash=cgs_hash,
            waiver=request.waiver,
            validation_summary=dict(validation_report.summary),
        )
        
        # Persist
        self.repo.create(
            revision_id=request.revision_id,
            approved_by=approver,
            cas_hash=cas_hash,
            cgs_hash=cgs_hash,
            policy_id=request.policy_id,
            waiver=request.waiver,
        )
        
        del self.pending_requests[request_id]
        return record
    
    def check_approval_valid(self, revision_id: str, cas_hash: str, 
                             cgs_hash: str | None = None) -> bool:
        """Check if revision has valid approval."""
        return self.repo.verify_approval(revision_id, cas_hash, cgs_hash)
    
    def get_approval_history(self, revision_id: str) -> list[ApprovalRecord]:
        """Get approval history for revision."""
        approvals = self.repo.get_for_revision(revision_id)
        return [ApprovalRecord(
            revision_id=a["revision_id"],
            approved_by=a["approved_by"],
            approved_at=a["approved_at"],
            policy_id=a["policy_id"],
            cas_hash=a["cas_hash"],
            cgs_hash=a["cgs_hash"],
            waiver=a["waiver"],
        ) for a in approvals]
    
    def is_approval_stale(self, revision_id: str, cas_hash: str, 
                          cgs_hash: str | None = None) -> bool:
        """Check if approval is stale (revision changed since approval)."""
        return not self.check_approval_valid(revision_id, cas_hash, cgs_hash)
    
    def auto_approve_draft(self, revision_id: str, validation_report: ValidationReport,
                           cas_hash: str, cgs_hash: str | None) -> ApprovalRecord | None:
        """Auto-approve draft if policy allows and no errors."""
        policy = self.policies.get("draft")
        if not policy or not policy.auto_approve_on_pass:
            return None
        
        if validation_report.has_errors():
            return None
        
        # Create and process auto-approval request
        request = ApprovalRequest(
            revision_id=revision_id,
            policy_id="draft",
            requested_by="system",
            validation_report_id=validation_report.report_id,
        )
        
        return self.process_approval(
            request.request_id, "system", "approve",
            cas_hash=cas_hash, cgs_hash=cgs_hash
        )


class WaiverManager:
    """Manages professional review waivers."""
    
    def __init__(self):
        self.waivers: dict[str, dict] = {}
    
    def create_waiver(self, revision_id: str, rule_id: str, 
                      justified_by: str, justification: str,
                      authority: str) -> str:
        """Create a waiver for a validation rule."""
        waiver_id = str(uuid4())
        waiver = {
            "waiver_id": waiver_id,
            "revision_id": revision_id,
            "rule_id": rule_id,
            "justified_by": justified_by,
            "justification": justification,
            "authority": authority,
            "created_at": datetime.utcnow().isoformat() + "Z",
        }
        self.waivers[waiver_id] = waiver
        return waiver_id
    
    def get_waiver(self, waiver_id: str) -> dict | None:
        return self.waivers.get(waiver_id)
    
    def list_waivers_for_revision(self, revision_id: str) -> list[dict]:
        return [w for w in self.waivers.values() if w["revision_id"] == revision_id]
    
    def validate_waiver(self, waiver_id: str) -> tuple[bool, str]:
        """Validate waiver is properly authorized."""
        waiver = self.waivers.get(waiver_id)
        if not waiver:
            return False, "Waiver not found"
        
        # Check authority (simplified)
        if not waiver.get("authority"):
            return False, "No authority specified"
        
        return True, "Valid"


class ApprovalAuditor:
    """Audits approval history for compliance."""
    
    def __init__(self, repo: ApprovalRepository):
        self.repo = repo
    
    def audit_revision(self, revision_id: str) -> dict[str, Any]:
        """Audit approval trail for a revision."""
        approvals = self.repo.get_for_revision(revision_id)
        
        return {
            "revision_id": revision_id,
            "total_approvals": len(approvals),
            "latest_approval": approvals[0] if approvals else None,
            "all_approvals": approvals,
            "has_professional_review": any(a.get("policy_id") == "professional" for a in approvals),
            "has_waivers": any(a.get("waiver") for a in approvals),
        }
    
    def find_revisions_without_approval(self, project_id: str) -> list[str]:
        """Find revisions lacking approval."""
        # Would query all revisions and check approval status
        return []
    
    def generate_compliance_report(self, project_id: str) -> dict[str, Any]:
        """Generate compliance report for project."""
        return {
            "project_id": project_id,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "summary": "Compliance report placeholder",
        }