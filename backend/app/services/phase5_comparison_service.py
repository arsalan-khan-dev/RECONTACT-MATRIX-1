"""Immutable assessment history and comparison calculations."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.models.assessment import Assessment
from app.models.assessment_history import (
    AssessmentComparison,
    AssessmentFindingSnapshot,
    AssessmentSnapshot,
)
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
from app.schemas.phase5 import (
    AssessmentComparisonCreate,
    AssessmentComparisonRead,
)
from app.services.audit_service import AuditService


class ComparisonService:
    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.audit = audit_service or AuditService(db)

    def latest_snapshot(self, assessment_id: UUID) -> AssessmentSnapshot | None:
        if self.workspace_id is None:
            return None
        filters = [AssessmentSnapshot.assessment_id == assessment_id]
        filters.append(AssessmentSnapshot.workspace_id == self.workspace_id)
        return self.db.scalar(
            select(AssessmentSnapshot)
            .where(*filters)
            .order_by(
                AssessmentSnapshot.captured_at.desc(), AssessmentSnapshot.snapshot_version.desc()
            )
            .limit(1)
        )

    def snapshot_detail(self, snapshot_id: UUID) -> AssessmentSnapshot | None:
        if self.workspace_id is None:
            return None
        filters = [AssessmentSnapshot.id == snapshot_id]
        filters.append(AssessmentSnapshot.workspace_id == self.workspace_id)
        return self.db.scalar(select(AssessmentSnapshot).where(*filters))

    def list_snapshots(self, assessment_id: UUID) -> list[AssessmentSnapshot]:
        if self.workspace_id is None:
            raise NotFoundError("Assessment not found.")
        assessment_filters = [Assessment.id == assessment_id]
        assessment_filters.append(Assessment.workspace_id == self.workspace_id)
        if self.db.scalar(select(Assessment).where(*assessment_filters)) is None:
            raise NotFoundError("Assessment not found.")
        return list(
            self.db.scalars(
                select(AssessmentSnapshot)
                .where(AssessmentSnapshot.assessment_id == assessment_id)
                .order_by(AssessmentSnapshot.snapshot_version.desc())
            ).all()
        )

    def compare(
        self,
        payload: AssessmentComparisonCreate,
        actor: User,
    ) -> AssessmentComparisonRead:
        if payload.persist and actor.role == UserRole.VIEWER:
            self.audit.record_event(
                event_type="assessment.comparison.persist_denied",
                resource_type="assessment_comparison",
                resource_id=None,
                action="create",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={
                    "baseline_assessment_id": str(payload.baseline_assessment_id),
                    "current_assessment_id": str(payload.current_assessment_id),
                },
                strict=True,
            )
            raise AuthorizationError("Viewer accounts cannot persist assessment comparisons.")
        if self.workspace_id is None:
            raise NotFoundError("Assessment not found.")
        assessment_filters = [Assessment.workspace_id == self.workspace_id]
        baseline = self.db.scalar(
            select(Assessment).where(
                Assessment.id == payload.baseline_assessment_id,
                *assessment_filters,
            )
        )
        current = self.db.scalar(
            select(Assessment).where(
                Assessment.id == payload.current_assessment_id,
                *assessment_filters,
            )
        )
        if baseline is None or current is None:
            raise NotFoundError("Assessment not found.")
        if baseline.target_id != current.target_id and not payload.allow_cross_target:
            raise ConflictError("Cross-target comparison requires allow_cross_target=true.")

        baseline_snapshot = (
            self.snapshot_detail(payload.baseline_snapshot_id)
            if payload.baseline_snapshot_id
            else self.latest_snapshot(baseline.id)
        )
        current_snapshot = (
            self.snapshot_detail(payload.current_snapshot_id)
            if payload.current_snapshot_id
            else self.latest_snapshot(current.id)
        )
        if baseline_snapshot is None or current_snapshot is None:
            raise ConflictError("Both assessments require an immutable snapshot.")
        if (
            baseline_snapshot.assessment_id != baseline.id
            or current_snapshot.assessment_id != current.id
        ):
            raise ConflictError("Snapshot does not belong to the requested assessment.")

        baseline_rows = list(
            self.db.scalars(
                select(AssessmentFindingSnapshot).where(
                    AssessmentFindingSnapshot.assessment_snapshot_id == baseline_snapshot.id
                )
            ).all()
        )
        current_rows = list(
            self.db.scalars(
                select(AssessmentFindingSnapshot).where(
                    AssessmentFindingSnapshot.assessment_snapshot_id == current_snapshot.id
                )
            ).all()
        )
        baseline_by_fingerprint: dict[tuple[str, str], list[AssessmentFindingSnapshot]] = {}
        current_by_fingerprint: dict[tuple[str, str], list[AssessmentFindingSnapshot]] = {}
        for row in baseline_rows:
            key = (row.fingerprint if len(row.fingerprint) == 64 else "", row.origin)
            baseline_by_fingerprint.setdefault(key, []).append(row)
        for row in current_rows:
            key = (row.fingerprint if len(row.fingerprint) == 64 else "", row.origin)
            current_by_fingerprint.setdefault(key, []).append(row)

        classes: dict[str, int] = {
            "new": 0,
            "persistent": 0,
            "remediated": 0,
            "accepted_risk": 0,
            "false_positive": 0,
            "severity_changed": 0,
            "risk_score_changed": 0,
            "cvss_changed": 0,
            "origin_changed": 0,
            "unmatched": 0,
        }
        findings: list[dict[str, object]] = []

        matched_current: set[tuple[str, str]] = set()
        for key, baseline_matches in baseline_by_fingerprint.items():
            fingerprint, origin = key
            if not fingerprint:
                classes["unmatched"] += 1
                findings.append(
                    {
                        "fingerprint": "",
                        "origin": origin,
                        "classification": "unmatched",
                        "reason": "missing_fingerprint",
                    }
                )
                continue
            if len(baseline_matches) != 1:
                classes["unmatched"] += 1
                findings.append(
                    {
                        "fingerprint": fingerprint,
                        "classification": "unmatched",
                        "reason": "ambiguous_baseline",
                    }
                )
                continue
            baseline_row = baseline_matches[0]
            current_matches = [
                row
                for (candidate_fingerprint, _origin), rows in current_by_fingerprint.items()
                if candidate_fingerprint == fingerprint
                for row in rows
            ]
            if len(current_matches) != 1:
                if len(current_matches) == 0:
                    classification = (
                        baseline_row.status
                        if baseline_row.status in ("remediated", "false_positive", "accepted_risk")
                        else "remediated"
                    )
                else:
                    classification = "unmatched"
                classes[classification] += 1
                findings.append(
                    {
                        "fingerprint": fingerprint,
                        "classification": classification,
                        "baseline": {
                            "severity": baseline_row.severity,
                            "status": baseline_row.status,
                            "origin": baseline_row.origin,
                        },
                    }
                )
                continue
            current_row = current_matches[0]
            matched_current.add(key)
            matched_current.add((fingerprint, current_row.origin))
            if baseline_row.origin != current_row.origin:
                classification = "origin_changed"
            elif current_row.status in (
                "remediated",
                "false_positive",
                "accepted_risk",
            ) and baseline_row.status not in ("remediated", "false_positive", "accepted_risk"):
                classification = current_row.status
            elif baseline_row.severity != current_row.severity:
                classification = "severity_changed"
            elif baseline_row.risk_score != current_row.risk_score:
                classification = "risk_score_changed"
            elif (
                baseline_row.cvss_score != current_row.cvss_score
                or baseline_row.cvss_vector != current_row.cvss_vector
                or baseline_row.cvss_severity != current_row.cvss_severity
                or baseline_row.cvss_version != current_row.cvss_version
            ):
                classification = "cvss_changed"
            else:
                classification = "persistent"
            classes[classification] += 1
            findings.append(
                {
                    "fingerprint": fingerprint,
                    "classification": classification,
                    "baseline": {
                        "severity": baseline_row.severity,
                        "status": baseline_row.status,
                        "risk_score": baseline_row.risk_score,
                        "cvss_score": baseline_row.cvss_score,
                        "origin": baseline_row.origin,
                    },
                    "current": {
                        "severity": current_row.severity,
                        "status": current_row.status,
                        "risk_score": current_row.risk_score,
                        "cvss_score": current_row.cvss_score,
                        "origin": current_row.origin,
                    },
                }
            )

        for key, current_matches in current_by_fingerprint.items():
            fingerprint, origin = key
            if key in matched_current:
                continue
            if not fingerprint:
                classes["unmatched"] += 1
                findings.append(
                    {
                        "fingerprint": fingerprint,
                        "classification": "unmatched",
                        "reason": "missing_fingerprint",
                    }
                )
                continue
            if len(current_matches) != 1:
                classes["unmatched"] += 1
                findings.append(
                    {
                        "fingerprint": fingerprint,
                        "classification": "unmatched",
                        "reason": "ambiguous_current",
                    }
                )
            else:
                classes["new"] += 1
                findings.append(
                    {
                        "fingerprint": fingerprint,
                        "classification": "new",
                        "current": {
                            "severity": current_matches[0].severity,
                            "status": current_matches[0].status,
                            "origin": current_matches[0].origin,
                        },
                    }
                )

        result_payload = {
            "summary": classes,
            "findings": findings,
            "limitations": [
                "Comparison is based only on immutable stored snapshots.",
                "Ambiguous fingerprints remain unmatched.",
                "Synthetic or imported provenance is not verification evidence.",
            ],
        }
        encoded = json.dumps(result_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        result_hash = hashlib.sha256(encoded).hexdigest()
        now = datetime.now(UTC)

        comparison_id: UUID | None = None
        if payload.persist:
            comparison = AssessmentComparison(
                workspace_id=self.workspace_id,
                baseline_assessment_id=baseline.id,
                current_assessment_id=current.id,
                baseline_snapshot_id=baseline_snapshot.id,
                current_snapshot_id=current_snapshot.id,
                result_payload=result_payload,
                result_hash=result_hash,
                calculated_by=actor.id,
                calculated_at=now,
            )
            self.db.add(comparison)
            self.db.flush()
            comparison_id = comparison.id
            self.audit.record_event(
                event_type="assessment.comparison.created",
                resource_type="assessment_comparison",
                resource_id=str(comparison.id),
                action="create",
                outcome=AuditOutcome.SUCCESS,
                actor=actor,
                metadata={
                    "baseline_assessment_id": str(baseline.id),
                    "current_assessment_id": str(current.id),
                    "baseline_snapshot_id": str(baseline_snapshot.id),
                    "current_snapshot_id": str(current_snapshot.id),
                },
                strict=True,
            )

        return AssessmentComparisonRead(
            id=comparison_id,
            baseline_assessment_id=baseline.id,
            current_assessment_id=current.id,
            baseline_snapshot_id=baseline_snapshot.id,
            current_snapshot_id=current_snapshot.id,
            result_payload=result_payload,
            result_hash=result_hash,
            calculated_at=now,
        )
