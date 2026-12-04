"""Validation reporting and formatting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from io import StringIO

from ..core.entities import ValidationStatus
from .engine import ValidationReport, ValidationResult


@dataclass
class ReportFormat:
    """Report output format."""
    TEXT = "text"
    JSON = "json"
    HTML = "html"
    MARKDOWN = "markdown"


class ValidationReporter:
    """Formats validation reports for output."""
    
    def __init__(self, format: str = ReportFormat.TEXT):
        self.format = format
    
    def generate(self, report: ValidationReport) -> str:
        """Generate formatted report."""
        if self.format == ReportFormat.TEXT:
            return self._generate_text(report)
        elif self.format == ReportFormat.JSON:
            return self._generate_json(report)
        elif self.format == ReportFormat.MARKDOWN:
            return self._generate_markdown(report)
        elif self.format == ReportFormat.HTML:
            return self._generate_html(report)
        else:
            return self._generate_text(report)
    
    def _generate_text(self, report: ValidationReport) -> str:
        out = StringIO()
        out.write("=" * 60 + "\n")
        out.write(f"VALIDATION REPORT\n")
        out.write("=" * 60 + "\n")
        out.write(f"Revision: {report.revision_id}\n")
        out.write(f"Scope: {report.scope}\n")
        out.write(f"Generated: {report.created_at}\n")
        out.write("-" * 60 + "\n")
        
        # Summary
        out.write(f"Summary: ")
        summary_parts = []
        for status, count in report.summary.items():
            summary_parts.append(f"{status.upper()}: {count}")
        out.write(", ".join(summary_parts) + "\n")
        out.write("-" * 60 + "\n\n")
        
        # Results grouped by status
        status_order = [ValidationStatus.ERROR, ValidationStatus.WARNING, 
                       ValidationStatus.REVIEW, ValidationStatus.PASS,
                       ValidationStatus.NOT_EVALUATED, ValidationStatus.NOT_IMPLEMENTED]
        
        for status in status_order:
            results = [r for r in report.results if r.status == status]
            if not results:
                continue
            
            out.write(f"\n{status.value.upper()} ({len(results)}):\n")
            out.write("-" * 40 + "\n")
            
            for result in results:
                out.write(f"  [{result.rule_id}] {result.message}\n")
                if result.evidence:
                    out.write(f"    Type: {result.evidence.rule_type.value}\n")
                    if result.evidence.data:
                        for k, v in result.evidence.data.items():
                            out.write(f"    {k}: {v}\n")
        
        return out.getvalue()
    
    def _generate_json(self, report: ValidationReport) -> str:
        import json
        data = {
            "report_id": report.report_id,
            "revision_id": report.revision_id,
            "scope": report.scope,
            "created_at": report.created_at,
            "summary": report.summary,
            "results": [
                {
                    "rule_id": r.rule_id,
                    "rule_type": r.rule_type.value,
                    "status": r.status.value,
                    "message": r.message,
                    "severity": r.severity,
                    "evidence": r.evidence.__dict__ if r.evidence else None,
                }
                for r in report.results
            ],
        }
        return json.dumps(data, indent=2)
    
    def _generate_markdown(self, report: ValidationReport) -> str:
        out = StringIO()
        out.write(f"# Validation Report\n\n")
        out.write(f"**Revision:** {report.revision_id}\n")
        out.write(f"**Scope:** {report.scope}\n")
        out.write(f"**Generated:** {report.created_at}\n\n")
        
        out.write("## Summary\n\n")
        for status, count in report.summary.items():
            out.write(f"- **{status.upper()}**: {count}\n")
        out.write("\n")
        
        for status in [ValidationStatus.ERROR, ValidationStatus.WARNING, 
                       ValidationStatus.REVIEW, ValidationStatus.PASS]:
            results = [r for r in report.results if r.status == status]
            if not results:
                continue
            
            out.write(f"## {status.value.title()} ({len(results)})\n\n")
            for result in results:
                out.write(f"### {result.rule_id}\n")
                out.write(f"{result.message}\n\n")
        
        return out.getvalue()
    
    def _generate_html(self, report: ValidationReport) -> str:
        out = StringIO()
        out.write("<html><head><style>")
        out.write("body { font-family: sans-serif; margin: 20px; }")
        out.write(".error { color: #d32f2f; } .warning { color: #f57c00; }")
        out.write(".pass { color: #388e3c; } .review { color: #1976d2; }")
        out.write("table { border-collapse: collapse; width: 100%; }")
        out.write("th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }")
        out.write("th { background-color: #f5f5f5; }")
        out.write("</style></head><body>")
        
        out.write(f"<h1>Validation Report</h1>")
        out.write(f"<p><strong>Revision:</strong> {report.revision_id}</p>")
        out.write(f"<p><strong>Scope:</strong> {report.scope}</p>")
        out.write(f"<p><strong>Generated:</strong> {report.created_at}</p>")
        
        out.write("<h2>Summary</h2><table>")
        out.write("<tr><th>Status</th><th>Count</th></tr>")
        for status, count in report.summary.items():
            out.write(f"<tr class='{status}'><td>{status.upper()}</td><td>{count}</td></tr>")
        out.write("</table>")
        
        for status in [ValidationStatus.ERROR, ValidationStatus.WARNING, 
                       ValidationStatus.REVIEW, ValidationStatus.PASS]:
            results = [r for r in report.results if r.status == status]
            if not results:
                continue
            
            out.write(f"<h2>{status.value.title()} ({len(results)})</h2>")
            out.write("<table>")
            out.write("<tr><th>Rule</th><th>Message</th><th>Severity</th></tr>")
            for result in results:
                out.write(f"<tr class='{status.value}'>")
                out.write(f"<td>{result.rule_id}</td>")
                out.write(f"<td>{result.message}</td>")
                out.write(f"<td>{result.severity}</td>")
                out.write("</tr>")
            out.write("</table>")
        
        out.write("</body></html>")
        return out.getvalue()


class ValidationSummaryGenerator:
    """Generates executive summaries of validation reports."""
    
    @staticmethod
    def generate_executive_summary(report: ValidationReport) -> str:
        """Generate one-paragraph executive summary."""
        total = sum(report.summary.values())
        errors = report.summary.get("error", 0)
        warnings = report.summary.get("warning", 0)
        passed = report.summary.get("pass", 0)
        
        if errors > 0:
            status = "FAILED"
        elif warnings > 0:
            status = "PASSED WITH WARNINGS"
        else:
            status = "PASSED"
        
        return (f"Validation {status}: {total} checks run, "
                f"{passed} passed, {warnings} warnings, {errors} errors. "
                f"Revision {report.revision_id} {'cannot be approved' if errors > 0 else 'is ready for review'}.")
    
    @staticmethod
    def generate_approval_recommendation(report: ValidationReport) -> dict[str, Any]:
        """Generate approval recommendation."""
        errors = report.summary.get("error", 0)
        warnings = report.summary.get("warning", 0)
        reviews = report.summary.get("review", 0)
        
        if errors > 0:
            return {
                "recommendation": "REJECT",
                "reason": f"{errors} blocking errors must be resolved",
                "blockers": [r.message for r in report.results if r.status == ValidationStatus.ERROR],
            }
        elif reviews > 0:
            return {
                "recommendation": "REQUIRES_REVIEW",
                "reason": f"{reviews} items require professional review",
                "items": [r.message for r in report.results if r.status == ValidationStatus.REVIEW],
            }
        elif warnings > 0:
            return {
                "recommendation": "APPROVE_WITH_ACKNOWLEDGMENT",
                "reason": f"{warnings} warnings acknowledged",
                "warnings": [r.message for r in report.results if r.status == ValidationStatus.WARNING],
            }
        else:
            return {
                "recommendation": "APPROVE",
                "reason": "All checks passed",
            }


def create_reporter(format: str = ReportFormat.TEXT) -> ValidationReporter:
    return ValidationReporter(format)