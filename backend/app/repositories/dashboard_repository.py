"""PostgreSQL aggregates for Phase 5 dashboard metrics."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assessment import Assessment
from app.models.finding import Finding
from app.models.finding_evidence import FindingEvidence
from app.models.security_intelligence import FindingScoreAssessment


class DashboardRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _assessment_filters(
        self,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        target_id: UUID | None,
        assessment_type: str | None,
        assessment_status: str | None,
    ) -> list:
        filters = []
        if date_from is not None:
            filters.append(Assessment.created_at >= date_from)
        if date_to is not None:
            filters.append(Assessment.created_at < date_to)
        if target_id is not None:
            filters.append(Assessment.target_id == target_id)
        if assessment_type:
            filters.append(Assessment.assessment_type == assessment_type)
        if assessment_status:
            filters.append(Assessment.status == assessment_status)
        return filters

    def summary(
        self,
        *,
        workspace_id: UUID | None = None,
        date_from: datetime | None,
        date_to: datetime | None,
        target_id: UUID | None,
        assessment_type: str | None,
        assessment_status: str | None,
        finding_status: str | None,
        finding_severity: str | None,
        origin: str | None,
    ) -> dict[str, object]:
        if workspace_id is None:
            return {
                "total_assessments": 0,
                "assessment_status_distribution": {
                    value: 0
                    for value in (
                        "draft",
                        "pending_approval",
                        "approved",
                        "in_progress",
                        "completed",
                        "cancelled",
                    )
                },
                "assessment_type_distribution": {"web": 0, "api": 0, "hybrid": 0},
                "total_findings": 0,
                "finding_severity_distribution": {
                    value: 0 for value in ("critical", "high", "medium", "low", "info")
                },
                "finding_status_distribution": {
                    value: 0
                    for value in (
                        "open",
                        "triaged",
                        "remediated",
                        "false_positive",
                        "accepted_risk",
                    )
                },
                "cvss_distribution": {
                    value: 0
                    for value in ("none", "low", "medium", "high", "critical", "not_scored")
                },
                "confidence_distribution": {
                    value: 0
                    for value in ("tentative", "firm", "confirmed", "not_scored")
                },
                "total_evidence": 0,
                "accepted_risk_count": 0,
                "remediation_progress": {
                    "open": 0,
                    "triaged": 0,
                    "remediated": 0,
                    "false_positive": 0,
                    "accepted_risk": 0,
                    "remediation_rate": 0.0,
                },
            }
        assessment_filters = self._assessment_filters(
            date_from=date_from,
            date_to=date_to,
            target_id=target_id,
            assessment_type=assessment_type,
            assessment_status=assessment_status,
        )
        assessment_filters.append(Assessment.workspace_id == workspace_id)
        finding_filters = [
            Assessment.id == Finding.assessment_id,
            *assessment_filters,
        ]
        if finding_status:
            finding_filters.append(Finding.status == finding_status)
        if finding_severity:
            finding_filters.append(Finding.severity == finding_severity)
        if origin:
            finding_filters.append(Finding.origin == origin)

        total_assessments = int(
            self.db.scalar(select(func.count()).select_from(Assessment).where(*assessment_filters))
            or 0
        )

        status_distribution = {
            value: 0
            for value in (
                "draft",
                "pending_approval",
                "approved",
                "in_progress",
                "completed",
                "cancelled",
            )
        }
        for value, count in self.db.execute(
            select(Assessment.status, func.count())
            .where(*assessment_filters)
            .group_by(Assessment.status)
        ).all():
            status_distribution[value.value] = int(count)

        type_distribution = {"web": 0, "api": 0, "hybrid": 0}
        for value, count in self.db.execute(
            select(Assessment.assessment_type, func.count())
            .where(*assessment_filters)
            .group_by(Assessment.assessment_type)
        ).all():
            type_distribution[value.value] = int(count)

        severity_distribution = {
            value: 0 for value in ("critical", "high", "medium", "low", "info")
        }
        for value, count in self.db.execute(
            select(Finding.severity, func.count())
            .select_from(Finding)
            .join(Assessment, Assessment.id == Finding.assessment_id)
            .where(*finding_filters)
            .group_by(Finding.severity)
        ).all():
            severity_distribution[value.value] = int(count)

        finding_status_distribution = {
            value: 0
            for value in ("open", "triaged", "remediated", "false_positive", "accepted_risk")
        }
        for value, count in self.db.execute(
            select(Finding.status, func.count())
            .select_from(Finding)
            .join(Assessment, Assessment.id == Finding.assessment_id)
            .where(*finding_filters)
            .group_by(Finding.status)
        ).all():
            finding_status_distribution[value.value] = int(count)

        cvss_distribution = {
            "none": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
            "critical": 0,
            "not_scored": 0,
        }
        finding_ids = list(
            self.db.scalars(
                select(Finding.id)
                .select_from(Finding)
                .join(Assessment, Assessment.id == Finding.assessment_id)
                .where(*finding_filters)
            ).all()
        )
        scored_ids = set()
        for finding_id in finding_ids:
            latest = self.db.scalar(
                select(FindingScoreAssessment)
                .where(FindingScoreAssessment.finding_id == finding_id)
                .order_by(
                    FindingScoreAssessment.created_at.desc(), FindingScoreAssessment.id.desc()
                )
                .limit(1)
            )
            if latest is None:
                cvss_distribution["not_scored"] += 1
                continue
            scored_ids.add(finding_id)
            value = latest.cvss_score
            band = (
                "none"
                if value == 0
                else "low"
                if value < 4
                else "medium"
                if value < 7
                else "high"
                if value < 9
                else "critical"
            )
            cvss_distribution[band] += 1

        confidence_distribution = {"tentative": 0, "firm": 0, "confirmed": 0, "not_scored": 0}
        for finding_id in finding_ids:
            latest = self.db.scalar(
                select(FindingScoreAssessment)
                .where(FindingScoreAssessment.finding_id == finding_id)
                .order_by(
                    FindingScoreAssessment.created_at.desc(), FindingScoreAssessment.id.desc()
                )
                .limit(1)
            )
            key = latest.confidence.value if latest is not None else "not_scored"
            confidence_distribution[key] += 1

        total_findings = len(finding_ids)
        total_evidence = int(
            self.db.scalar(
                select(func.count())
                .select_from(FindingEvidence)
                .join(Finding, FindingEvidence.finding_id == Finding.id)
                .join(Assessment, Assessment.id == Finding.assessment_id)
                .where(*finding_filters)
            )
            or 0
        )

        remediation_progress = finding_status_distribution.copy()
        resolved = (
            remediation_progress["remediated"]
            + remediation_progress["false_positive"]
            + remediation_progress["accepted_risk"]
        )
        remediation_progress["remediation_rate"] = (
            round(resolved / total_findings * 100, 2) if total_findings else 0.0
        )

        return {
            "total_assessments": total_assessments,
            "assessment_status_distribution": status_distribution,
            "assessment_type_distribution": type_distribution,
            "total_findings": total_findings,
            "finding_severity_distribution": severity_distribution,
            "finding_status_distribution": finding_status_distribution,
            "cvss_distribution": cvss_distribution,
            "confidence_distribution": confidence_distribution,
            "total_evidence": total_evidence,
            "accepted_risk_count": finding_status_distribution["accepted_risk"],
            "remediation_progress": remediation_progress,
        }

    def recent_assessments(
        self,
        limit: int,
        offset: int,
        workspace_id: UUID | None = None,
    ) -> tuple[list[Assessment], int]:
        if workspace_id is None:
            return [], 0
        filters = [Assessment.workspace_id == workspace_id]
        total = int(
            self.db.scalar(
                select(func.count()).select_from(Assessment).where(*filters)
            )
            or 0
        )
        rows = list(
            self.db.scalars(
                select(Assessment)
                .where(*filters)
                .order_by(Assessment.created_at.desc(), Assessment.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return rows, total

    def recent_findings(
        self,
        limit: int,
        offset: int,
        workspace_id: UUID | None = None,
    ) -> tuple[list[Finding], int]:
        if workspace_id is None:
            return [], 0
        filters = [Finding.workspace_id == workspace_id]
        total = int(
            self.db.scalar(
                select(func.count()).select_from(Finding).where(*filters)
            )
            or 0
        )
        rows = list(
            self.db.scalars(
                select(Finding)
                .where(*filters)
                .order_by(Finding.created_at.desc(), Finding.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return rows, total

    def trends(
        self,
        *,
        granularity: str,
        date_from: datetime | None,
        date_to: datetime | None,
        workspace_id: UUID | None = None,
    ) -> list[dict[str, object]]:
        period = {"day": "day", "week": "week", "month": "month"}[granularity]
        if workspace_id is None:
            return []
        assessment_filters = [Assessment.workspace_id == workspace_id]
        finding_filters = [Finding.workspace_id == workspace_id]
        if date_from is not None:
            assessment_filters.append(Assessment.created_at >= date_from)
            finding_filters.append(Finding.created_at >= date_from)
        if date_to is not None:
            assessment_filters.append(Assessment.created_at < date_to)
            finding_filters.append(Finding.created_at < date_to)

        assessment_period = func.date_trunc(period, Assessment.created_at)
        finding_period = func.date_trunc(period, Finding.created_at)
        remediated_period = func.date_trunc(period, Finding.updated_at)
        assessment_rows = self.db.execute(
            select(assessment_period.label("period"), func.count())
            .where(*assessment_filters)
            .group_by(assessment_period)
            .order_by(assessment_period)
        ).all()
        finding_rows = self.db.execute(
            select(finding_period.label("period"), func.count())
            .where(*finding_filters)
            .group_by(finding_period)
            .order_by(finding_period)
        ).all()
        remediated_rows = self.db.execute(
            select(remediated_period.label("period"), func.count())
            .where(Finding.status == "remediated", *finding_filters)
            .group_by(remediated_period)
        ).all()

        assessments_by_period = {row.period.isoformat(): int(row.count) for row in assessment_rows}
        findings_by_period = {row.period.isoformat(): int(row.count) for row in finding_rows}
        remediated_by_period = {row.period.isoformat(): int(row.count) for row in remediated_rows}
        periods = sorted(
            set(assessments_by_period) | set(findings_by_period) | set(remediated_by_period)
        )
        return [
            {
                "period": period,
                "total_assessments": assessments_by_period.get(period, 0),
                "total_findings": findings_by_period.get(period, 0),
                "remediated_findings": remediated_by_period.get(period, 0),
            }
            for period in periods
        ]
