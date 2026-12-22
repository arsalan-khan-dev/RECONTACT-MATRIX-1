"""Append-only snapshot capture for completed assessments."""

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.sanitization import sanitize_mapping, sanitize_string
from app.models.assessment import Assessment
from app.models.assessment_history import AssessmentFindingSnapshot, AssessmentSnapshot
from app.models.assessment_run import AssessmentRun
from app.models.audit_log import AuditOutcome
from app.models.finding import Finding
from app.models.finding_evidence import FindingEvidence
from app.models.security_intelligence import FindingScoreAssessment, FindingSource
from app.models.user import User
from app.services.audit_service import AuditService


def canonical_fingerprint(finding: Finding) -> str:
    return hashlib.sha256(
        json.dumps(
            {
                "version": 2,
                "origin": finding.origin.value,
                "category": " ".join(
                    unicodedata.normalize("NFKC", finding.category).strip().casefold().split()
                ),
                "title": " ".join(
                    unicodedata.normalize("NFKC", finding.title).strip().casefold().split()
                ),
                "affected_component": " ".join(
                    unicodedata.normalize("NFKC", finding.affected_component)
                    .strip()
                    .casefold()
                    .split()
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


class SnapshotService:
    def __init__(self, db: Session, audit_service: AuditService | None = None) -> None:
        self.db = db
        self.audit = audit_service or AuditService(db)

    def _latest_score(self, finding_id: UUID) -> FindingScoreAssessment | None:
        stmt = (
            select(FindingScoreAssessment)
            .where(FindingScoreAssessment.finding_id == finding_id)
            .order_by(FindingScoreAssessment.created_at.desc(), FindingScoreAssessment.id.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_latest_snapshot(self, assessment_id: UUID) -> AssessmentSnapshot | None:
        stmt = (
            select(AssessmentSnapshot)
            .where(AssessmentSnapshot.assessment_id == assessment_id)
            .order_by(AssessmentSnapshot.snapshot_version.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def create_completed_snapshot(self, assessment: Assessment, actor: User) -> AssessmentSnapshot:
        if assessment.status.value != "completed":
            raise ConflictError("Only completed assessments can receive a completion snapshot.")
        existing = self.get_latest_snapshot(assessment.id)
        if existing is not None:
            return existing

        now = datetime.now(UTC)
        findings = list(
            self.db.scalars(
                select(Finding)
                .where(Finding.assessment_id == assessment.id)
                .order_by(Finding.created_at)
            ).all()
        )
        evidence_counts: dict[str, int] = {}
        severity: dict[str, int] = {}
        status_counts: dict[str, int] = {}
        cvss_counts = {"none": 0, "low": 0, "medium": 0, "high": 0, "critical": 0, "not_scored": 0}
        confidence_counts = {"tentative": 0, "firm": 0, "confirmed": 0, "not_scored": 0}
        origin_counts = {"synthetic_fixture": 0, "authorized_import": 0, "unknown": 0, "legacy": 0}

        snapshot = AssessmentSnapshot(
            workspace_id=assessment.workspace_id,
            assessment_id=assessment.id,
            snapshot_version=1,
            captured_at=now,
            assessment_status=assessment.status.value,
            assessment_type=assessment.assessment_type.value,
            target_id=assessment.target_id,
            scope_policy_id=assessment.scope_policy_id,
            scope_policy_version=assessment.scope_policy.version,
            aggregate_payload={},
            timeline_payload={},
            source_hash="0" * 64,
            created_by=actor.id,
        )

        for finding in findings:
            severity[finding.severity.value] = severity.get(finding.severity.value, 0) + 1
            status_counts[finding.status.value] = status_counts.get(finding.status.value, 0) + 1
            source = self.db.scalar(
                select(FindingSource)
                .where(FindingSource.finding_id == finding.id)
                .order_by(FindingSource.created_at.asc())
                .limit(1)
            )
            origin = source.origin.value if source is not None else finding.origin.value
            if origin not in origin_counts:
                origin = "unknown"
            origin_counts[origin] += 1

            score = self._latest_score(finding.id)
            if score is None:
                cvss_counts["not_scored"] += 1
                confidence_counts["not_scored"] += 1
            else:
                value = score.cvss_score
                if value == 0:
                    band = "none"
                elif value < 4:
                    band = "low"
                elif value < 7:
                    band = "medium"
                elif value < 9:
                    band = "high"
                else:
                    band = "critical"
                cvss_counts[band] += 1
                confidence_counts[score.confidence.value] = (
                    confidence_counts.get(score.confidence.value, 0) + 1
                )

            evidence_count = int(
                self.db.scalar(
                    select(func.count())
                    .select_from(FindingEvidence)
                    .where(FindingEvidence.finding_id == finding.id)
                )
                or 0
            )
            if evidence_count:
                evidence_counts["total"] = evidence_counts.get("total", 0) + evidence_count

        runs = list(
            self.db.scalars(
                select(AssessmentRun)
                .where(AssessmentRun.assessment_id == assessment.id)
                .order_by(AssessmentRun.run_number)
            ).all()
        )
        execution_runs = []
        execution_mode_counts: dict[str, int] = {}
        for run in runs:
            execution_mode_counts[run.execution_mode] = (
                execution_mode_counts.get(run.execution_mode, 0) + 1
            )
            result = run.result_summary or {}
            checks = result.get("checks", {})
            api_metadata = {}
            if isinstance(checks, dict) and isinstance(checks.get("endpoint_inventory"), list):
                endpoints = checks["endpoint_inventory"]
                summarized_endpoints = []
                for endpoint in endpoints[:5]:
                    if not isinstance(endpoint, dict):
                        continue
                    parameters = endpoint.get("parameters", [])
                    request_schemas = endpoint.get("request_schemas", [])
                    response_schemas = endpoint.get("response_schemas", [])
                    authentication = endpoint.get("authentication", {})
                    access_control = endpoint.get("access_control", {})
                    summarized_endpoints.append(
                        {
                            "method": endpoint.get("method"),
                            "path": sanitize_string(
                                str(endpoint.get("path", "")),
                                max_length=160,
                            ),
                            "operation_id": endpoint.get("operation_id"),
                            "parameters": [
                                {
                                    "name": item.get("name"),
                                    "location": item.get("location"),
                                    "required": item.get("required"),
                                    "schema_type": item.get("schema_type"),
                                }
                                for item in parameters[:3]
                                if isinstance(item, dict)
                            ]
                            if isinstance(parameters, list)
                            else [],
                            "request_schema_types": [
                                item.get("schema", {}).get("type")
                                for item in request_schemas[:2]
                                if isinstance(item, dict) and isinstance(item.get("schema"), dict)
                            ]
                            if isinstance(request_schemas, list)
                            else [],
                            "response_schema_types": [
                                item.get("schema", {}).get("type")
                                for item in response_schemas[:2]
                                if isinstance(item, dict) and isinstance(item.get("schema"), dict)
                            ]
                            if isinstance(response_schemas, list)
                            else [],
                            "auth_required": authentication.get("required", False)
                            if isinstance(authentication, dict)
                            else False,
                            "documented_auth_responses": access_control.get(
                                "documented_responses", []
                            )
                            if isinstance(access_control, dict)
                            else [],
                        }
                    )
                api_metadata = {
                    "endpoint_count": len(endpoints),
                    "endpoints": summarized_endpoints,
                    "authentication_metadata": checks.get("authentication_metadata", {}),
                    "access_control_metadata": checks.get("access_control_metadata", {}),
                }
            execution_runs.append(
                {
                    "run_id": str(run.id),
                    "run_number": run.run_number,
                    "execution_mode": run.execution_mode,
                    "adapter_id": run.adapter_id,
                    "status": run.status.value,
                    "requested_at": run.requested_at.isoformat(),
                    "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                    "provenance": result.get("provenance", "not_executed"),
                    "request_count": result.get("request_count", 0),
                    "finding_count": result.get("findings_created", 0),
                    "api_metadata": api_metadata,
                }
            )

        aggregate = sanitize_mapping(
            {
                "total_findings": len(findings),
                "target_name": sanitize_string(
                    assessment.target.name,
                    max_length=150,
                ),
                "severity": severity,
                "status": status_counts,
                "cvss": cvss_counts,
                "confidence": confidence_counts,
                "origin": origin_counts,
                "evidence": evidence_counts,
                "execution_modes": execution_mode_counts,
                "execution_runs": execution_runs,
            }
        )
        timeline = sanitize_mapping(
            {
                "created_at": assessment.created_at.isoformat(),
                "approved_at": assessment.approved_at.isoformat()
                if assessment.approved_at
                else None,
                "started_at": assessment.started_at.isoformat() if assessment.started_at else None,
                "completed_at": assessment.completed_at.isoformat()
                if assessment.completed_at
                else None,
                "approved_by": str(assessment.approved_by) if assessment.approved_by else None,
                "created_by": str(assessment.created_by),
            }
        )
        finding_payloads: list[dict[str, object]] = []
        finding_rows: list[AssessmentFindingSnapshot] = []
        for finding in findings:
            source = self.db.scalar(
                select(FindingSource)
                .where(FindingSource.finding_id == finding.id)
                .order_by(FindingSource.created_at.asc())
                .limit(1)
            )
            origin = source.origin.value if source is not None else finding.origin.value
            fingerprint = (
                source.fingerprint if source is not None else canonical_fingerprint(finding)
            )
            score = self._latest_score(finding.id)
            finding_snapshot = AssessmentFindingSnapshot(
                workspace_id=finding.workspace_id,
                finding_id=finding.id,
                fingerprint=fingerprint,
                title=sanitize_string(finding.title, max_length=200),
                category=sanitize_string(finding.category, max_length=100),
                affected_component=sanitize_string(finding.affected_component, max_length=255),
                check_id=finding.check_id,
                check_version=finding.check_version,
                affected_url=finding.affected_url,
                observed_at=finding.observed_at,
                severity=finding.severity.value,
                status=finding.status.value,
                risk_priority=finding.risk_priority.value,
                risk_score=float(finding.risk_score) if finding.risk_score is not None else None,
                origin=origin
                if origin in ("synthetic_fixture", "authorized_import")
                else "unknown",
                execution_mode=finding.execution_mode,
                cvss_vector=score.vector if score else None,
                cvss_score=score.cvss_score if score else None,
                cvss_severity=score.cvss_severity if score else None,
                cvss_version=score.cvss_version if score else None,
                confidence=score.confidence.value if score else None,
                confidence_basis=sanitize_string(score.confidence_basis, max_length=1000)
                if score
                else None,
                remediation_guidance=sanitize_string(finding.remediation_guidance, max_length=4000),
                captured_at=now,
            )
            finding_rows.append(finding_snapshot)
            finding_payloads.append(
                {
                    "finding_id": str(finding.id),
                    "fingerprint": finding_snapshot.fingerprint,
                    "title": finding_snapshot.title,
                    "severity": finding_snapshot.severity,
                    "status": finding_snapshot.status,
                    "risk_priority": finding_snapshot.risk_priority,
                    "risk_score": finding_snapshot.risk_score,
                    "origin": finding_snapshot.origin,
                    "execution_mode": finding_snapshot.execution_mode,
                    "check_id": finding_snapshot.check_id,
                    "check_version": finding_snapshot.check_version,
                    "affected_url": finding_snapshot.affected_url,
                    "observed_at": finding_snapshot.observed_at.isoformat()
                    if finding_snapshot.observed_at
                    else None,
                    "cvss_vector": finding_snapshot.cvss_vector,
                    "cvss_score": finding_snapshot.cvss_score,
                    "cvss_severity": finding_snapshot.cvss_severity,
                    "cvss_version": finding_snapshot.cvss_version,
                    "confidence": finding_snapshot.confidence,
                }
            )

        canonical = json.dumps(
            {
                "assessment_id": str(assessment.id),
                "aggregate": aggregate,
                "timeline": timeline,
                "findings": finding_payloads,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        snapshot.source_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        snapshot.aggregate_payload = aggregate
        snapshot.timeline_payload = timeline
        self.db.add(snapshot)
        self.db.flush()
        for finding_row in finding_rows:
            finding_row.assessment_snapshot_id = snapshot.id
            self.db.add(finding_row)
        self.db.flush()
        self.audit.record_event(
            event_type="assessment.snapshot.created",
            resource_type="assessment_snapshot",
            resource_id=str(snapshot.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "assessment_id": str(assessment.id),
                "snapshot_version": snapshot.snapshot_version,
                "finding_count": len(findings),
            },
            strict=True,
        )
        self.db.refresh(snapshot)
        return snapshot
