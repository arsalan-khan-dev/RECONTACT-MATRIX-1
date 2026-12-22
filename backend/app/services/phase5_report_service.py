"""Snapshot-bound report generation, lifecycle, and auditing."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.sanitization import sanitize_mapping, sanitize_string
from app.models.assessment import Assessment, AssessmentStatus
from app.models.assessment_history import AssessmentFindingSnapshot, AssessmentSnapshot
from app.models.audit_log import AuditOutcome
from app.models.reporting import ReportArtifact, ReportRecord
from app.models.user import User
from app.services.audit_service import AuditService
from app.services.phase5_snapshot_service import SnapshotService
from app.services.report_renderers import (
    TEMPLATE_VERSION,
    HtmlReportRenderer,
    JsonReportRenderer,
    MarkdownReportRenderer,
    PdfReportRenderer,
    ReportDocument,
)
from app.services.report_storage import ReportArtifactStore

MIME_TYPES = {
    "pdf": "application/pdf",
    "html": "text/html",
    "json": "application/json",
    "markdown": "text/markdown",
}


class ReportService:
    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        artifact_store: ReportArtifactStore | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.audit = audit_service or AuditService(db)
        self.store = artifact_store or ReportArtifactStore()

    def _audit(
        self,
        *,
        event_type: str,
        report_id: str,
        actor: User,
        outcome: AuditOutcome,
        metadata: dict[str, object],
    ) -> None:
        self.audit.record_event(
            event_type=event_type,
            resource_type="report",
            resource_id=report_id,
            action="report",
            outcome=outcome,
            actor=actor,
            metadata=metadata,
            strict=True,
        )

    def _build_document(
        self,
        assessment: Assessment,
        snapshot: AssessmentSnapshot,
        report_type: str,
    ) -> ReportDocument:
        finding_rows = list(
            self.db.scalars(
                select(AssessmentFindingSnapshot)
                .where(AssessmentFindingSnapshot.assessment_snapshot_id == snapshot.id)
                .order_by(AssessmentFindingSnapshot.title)
            ).all()
        )
        findings = [
            {
                "title": row.title,
                "category": row.category,
                "affected_component": row.affected_component,
                "severity": row.severity,
                "status": row.status,
                "risk_priority": row.risk_priority,
                "risk_score": row.risk_score,
                "origin": row.origin,
                "execution_mode": row.execution_mode,
                "check_id": getattr(row, "check_id", None),
                "check_version": getattr(row, "check_version", None),
                "affected_url": getattr(row, "affected_url", None),
                "observed_at": row.observed_at.isoformat() if row.observed_at else None,
                "confidence": row.confidence,
                "confidence_basis": row.confidence_basis,
                "remediation_guidance": row.remediation_guidance,
                "fingerprint": row.fingerprint,
                "cvss_vector": row.cvss_vector,
                "cvss_score": row.cvss_score,
                "cvss_severity": row.cvss_severity,
                "cvss_version": row.cvss_version,
            }
            for row in finding_rows
        ]
        executive_summary = (
            f"This {report_type} report summarizes {len(findings)} stored finding records "
            f"for the assessment snapshot captured at {snapshot.captured_at.isoformat()}."
        )
        if report_type == "executive":
            executive_summary = (
                f"Executive summary of stored assessment evidence. "
                f"{len(findings)} finding records are included."
            )
        document = ReportDocument(
            {
                "title": f"{assessment.name} - {report_type.title()} Security Report",
                "report_type": report_type,
                "template_version": TEMPLATE_VERSION,
                "generated_at": datetime.now(UTC).isoformat(),
                "executive_summary": executive_summary,
                "assessment": {
                    "id": str(assessment.id),
                    "name": sanitize_string(assessment.name, max_length=150),
                    "status": assessment.status.value,
                    "assessment_type": assessment.assessment_type.value,
                    "snapshot_id": str(snapshot.id),
                    "captured_at": snapshot.captured_at.isoformat(),
                    "completed_at": assessment.completed_at.isoformat()
                    if assessment.completed_at
                    else None,
                },
                "target": {
                    "id": str(assessment.target_id),
                    "name": sanitize_string(
                        snapshot.aggregate_payload.get("target_name", assessment.target.name),
                        max_length=150,
                    ),
                },
                "scope": {
                    "scope_policy_id": str(assessment.scope_policy_id),
                    "scope_policy_version": snapshot.scope_policy_version,
                },
                "authorizations": [],
                "summary": snapshot.aggregate_payload,
                "findings": findings,
                "evidence": snapshot.aggregate_payload.get("evidence", {}),
                "provenance": snapshot.aggregate_payload.get("origin", {}),
                "execution": {
                    "modes": snapshot.aggregate_payload.get("execution_modes", {}),
                    "runs": snapshot.aggregate_payload.get("execution_runs", []),
                },
                "advisories": [],
                "review_history": [],
                "timeline": snapshot.timeline_payload,
                "limitations": [
                    "This report contains stored records only; it does not confirm "
                    "real-world testing.",
                    "Synthetic fixtures and authorized imports are not independently "
                    "verified by report generation.",
                    "Controlled-local observations originate from the built-in fixture and "
                    "are not confirmed vulnerabilities or evidence from the target record. "
                    "OpenAPI authentication and access-control indicators are documentation "
                    "metadata only; no credentials or protected operations are replayed.",
                    "Authorized-architecture runs are governance-only. Authorized-config and "
                    "authorized-live runs require separate scope, authorization, approval, "
                    "adapter enablement, worker and egress controls; report generation "
                    "does not itself initiate external target execution.",
                    "AI or advisory content is advisory and cannot confirm a finding "
                    "or authorize an action.",
                    "The assessment lifecycle and scope policy are report metadata, "
                    "not target-execution approval.",
                ],
            }
        )
        return document

    def create_report(
        self,
        assessment_id: UUID,
        report_type: Literal["technical", "executive", "remediation", "full"],
        report_format: Literal["pdf", "html", "json", "markdown"],
        snapshot_id: UUID | None,
        actor: User,
    ) -> ReportRecord:
        if self.workspace_id is None:
            raise NotFoundError("Workspace context is required.")
        assessment = self.db.scalar(
            select(Assessment).where(
                Assessment.id == assessment_id,
                Assessment.workspace_id == self.workspace_id,
            )
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        if assessment.status != AssessmentStatus.COMPLETED:
            raise ConflictError("Only completed assessments are eligible for final reports.")

        snapshot = (
            self.db.scalar(
                select(AssessmentSnapshot).where(
                    AssessmentSnapshot.id == snapshot_id,
                    AssessmentSnapshot.workspace_id == self.workspace_id,
                )
            )
            if snapshot_id is not None
            else SnapshotService(self.db, self.audit).create_completed_snapshot(assessment, actor)
        )
        if snapshot is None or snapshot.assessment_id != assessment.id:
            raise ConflictError("Snapshot does not belong to the requested assessment.")
        if snapshot.workspace_id != self.workspace_id:
            raise NotFoundError("Snapshot not found.")
        if snapshot.assessment_status != "completed":
            raise ConflictError(
                "Only completed-assessment snapshots are eligible for final reports."
            )

        document = self._build_document(assessment, snapshot, report_type)
        sanitized_document = sanitize_mapping(dict(document), max_bytes=None)
        encoded_document = json.dumps(
            sanitized_document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        canonical_hash = hashlib.sha256(encoded_document).hexdigest()

        record = ReportRecord(
            workspace_id=self.workspace_id,
            assessment_id=assessment.id,
            snapshot_id=snapshot.id,
            report_type=report_type,
            format=report_format,
            template_version=TEMPLATE_VERSION,
            status="generating",
            parameters_payload={"report_type": report_type, "format": report_format},
            canonical_payload_hash=canonical_hash,
            created_by=actor.id,
        )
        self.db.add(record)
        self.db.flush()
        self._audit(
            event_type="report.generation.requested",
            report_id=str(record.id),
            actor=actor,
            outcome=AuditOutcome.SUCCESS,
            metadata={
                "assessment_id": str(assessment.id),
                "snapshot_id": str(snapshot.id),
                "report_type": report_type,
                "format": report_format,
                "template_version": TEMPLATE_VERSION,
            },
        )

        renderer = {
            "json": JsonReportRenderer(),
            "markdown": MarkdownReportRenderer(),
            "html": HtmlReportRenderer(),
            "pdf": PdfReportRenderer(),
        }[report_format]
        storage_key: str | None = None
        artifact: ReportArtifact | None = None
        try:
            data = renderer.render(document)
            storage_key = self.store.save(
                record.id,
                data,
                MIME_TYPES[report_format],
                workspace_id=self.workspace_id,
            )
            artifact = ReportArtifact(
                workspace_id=self.workspace_id,
                report_id=record.id,
                mime_type=MIME_TYPES[report_format],
                storage_key=storage_key,
                byte_size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
            record.status = "completed"
            record.completed_at = datetime.now(UTC)
            record.expires_at = datetime.now(UTC) + timedelta(days=30)
            self.db.add(artifact)
            self.db.flush()
            self._audit(
                event_type="report.generation.completed",
                report_id=str(record.id),
                actor=actor,
                outcome=AuditOutcome.SUCCESS,
                metadata={
                    "assessment_id": str(assessment.id),
                    "snapshot_id": str(snapshot.id),
                    "format": report_format,
                    "byte_size": len(data),
                },
            )
        except Exception:
            if storage_key is not None:
                try:
                    self.store.delete(storage_key)
                except Exception:
                    pass
            if artifact is not None:
                try:
                    self.db.delete(artifact)
                except Exception:
                    pass
            record.status = "failed"
            self.db.flush()
            self._audit(
                event_type="report.generation.failed",
                report_id=str(record.id),
                actor=actor,
                outcome=AuditOutcome.FAILURE,
                metadata={"report_type": report_type, "format": report_format},
            )
            raise
        self.db.refresh(record)
        return record

    def get_report(self, report_id: UUID) -> ReportRecord:
        if self.workspace_id is None:
            raise NotFoundError("Workspace context is required.")
        stmt = select(ReportRecord).where(
            ReportRecord.id == report_id,
            ReportRecord.workspace_id == self.workspace_id,
        )
        row = self.db.scalar(stmt)
        if row is None:
            raise NotFoundError("Report not found.")
        return row

    def load_artifact(self, report_id: UUID, report_format: str, actor: User) -> tuple[bytes, str]:
        report = self.get_report(report_id)
        if report.format != report_format:
            raise NotFoundError("Report format not found.")
        if report.expires_at is not None and report.expires_at <= datetime.now(UTC):
            raise AppError("Report artifact has expired.", code="report_expired", status_code=410)
        artifact = self.db.scalar(
            select(ReportArtifact).where(
                ReportArtifact.report_id == report.id,
                ReportArtifact.workspace_id == self.workspace_id,
            )
        )
        if artifact is None or report.status != "completed":
            raise NotFoundError("Report artifact not found.")
        data = self.store.load(artifact.storage_key)
        if len(data) != artifact.byte_size:
            raise ConflictError("Report artifact size check failed.")
        if hashlib.sha256(data).hexdigest() != artifact.sha256:
            raise ConflictError("Report artifact integrity check failed.")
        self._audit(
            event_type="report.accessed",
            report_id=str(report.id),
            actor=actor,
            outcome=AuditOutcome.SUCCESS,
            metadata={"format": report_format, "assessment_id": str(report.assessment_id)},
        )
        return data, artifact.mime_type

    def retire_report(self, report_id: UUID, actor: User) -> None:
        report = self.get_report(report_id)
        artifacts = list(
            self.db.scalars(
                select(ReportArtifact).where(ReportArtifact.report_id == report_id)
            ).all()
        )
        for artifact in artifacts:
            self.store.delete(artifact.storage_key)
            self.db.delete(artifact)
        self.db.delete(report)
        self.db.flush()
        self._audit(
            event_type="report.retired",
            report_id=str(report_id),
            actor=actor,
            outcome=AuditOutcome.SUCCESS,
            metadata={"assessment_id": str(report.assessment_id)},
        )
