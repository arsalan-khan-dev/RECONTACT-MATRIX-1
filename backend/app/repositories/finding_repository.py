"""Repository for Finding persistence, filtering, and risk aggregation."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.finding import (
    Finding,
    FindingOrigin,
    FindingSeverity,
    FindingStatus,
    RiskPriority,
)
from app.models.finding_evidence import FindingEvidence


class FindingRepository:
    """Encapsulates PostgreSQL operations for synthetic Finding records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, finding_id: UUID, workspace_id: UUID | None = None) -> Finding | None:
        """Fetch a finding by primary key."""
        if workspace_id is None:
            return None
        stmt = select(Finding).where(
            Finding.id == finding_id,
            Finding.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def list_profile_fixtures(
        self,
        assessment_id: UUID,
        profile_id: str,
        fixture_ids: list[str],
        workspace_id: UUID | None = None,
    ) -> list[Finding]:
        """Return persisted findings matching selected profile fixture identifiers."""
        if workspace_id is None:
            return []
        stmt = (
            select(Finding)
            .where(
                Finding.assessment_id == assessment_id,
                Finding.workspace_id == workspace_id,
                Finding.source_profile_id == profile_id,
                Finding.source_fixture_id.in_(fixture_ids),
            )
            .order_by(Finding.source_fixture_id.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_findings(
        self,
        *,
        workspace_id: UUID | None = None,
        assessment_id: UUID | None = None,
        target_id: UUID | None = None,
        severity: FindingSeverity | None = None,
        status: FindingStatus | None = None,
        category: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Finding], int]:
        """Return filtered, paginated findings ordered newest-first."""
        if workspace_id is None:
            return [], 0
        filters = [Finding.workspace_id == workspace_id]
        if assessment_id is not None:
            filters.append(Finding.assessment_id == assessment_id)
        if target_id is not None:
            filters.append(Finding.target_id == target_id)
        if severity is not None:
            filters.append(Finding.severity == severity)
        if status is not None:
            filters.append(Finding.status == status)
        if category:
            filters.append(Finding.category.ilike(f"%{category.strip()}%"))
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Finding.title.ilike(term), Finding.affected_component.ilike(term)))

        total_stmt = select(func.count()).select_from(Finding).where(*filters)
        total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Finding)
            .where(*filters)
            .order_by(Finding.created_at.desc(), Finding.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(items_stmt).all())
        return items, total

    def create(
        self,
        *,
        workspace_id: UUID,
        assessment_id: UUID,
        target_id: UUID,
        title: str,
        category: str,
        severity: FindingSeverity,
        risk_priority: RiskPriority,
        risk_score: Decimal | None,
        affected_component: str,
        description: str,
        remediation_guidance: str,
        created_by: UUID,
        origin: FindingOrigin = FindingOrigin.SYNTHETIC_FIXTURE,
        source_profile_id: str | None = None,
        source_fixture_id: str | None = None,
        source_fixture_version: str | None = None,
    ) -> Finding:
        """Insert a new open synthetic Finding."""
        finding = Finding(
            workspace_id=workspace_id,
            assessment_id=assessment_id,
            target_id=target_id,
            title=title,
            category=category,
            severity=severity,
            status=FindingStatus.OPEN,
            risk_priority=risk_priority,
            risk_score=risk_score,
            origin=origin,
            source_profile_id=source_profile_id,
            source_fixture_id=source_fixture_id,
            source_fixture_version=source_fixture_version,
            affected_component=affected_component,
            description=description,
            remediation_guidance=remediation_guidance,
            created_by=created_by,
        )
        self.db.add(finding)
        self.db.flush()
        return finding

    def save(self, finding: Finding) -> Finding:
        """Flush updates on an existing Finding."""
        self.db.add(finding)
        self.db.flush()
        return finding

    def get_risk_summary(
        self,
        *,
        target_id: UUID | None = None,
        assessment_id: UUID | None = None,
    ) -> tuple[int, int, int, dict[str, int], dict[str, int], dict[str, int]]:
        """Aggregate severity, status, priority, and evidence counts in PostgreSQL."""
        filters = []
        if target_id is not None:
            filters.append(Finding.target_id == target_id)
        if assessment_id is not None:
            filters.append(Finding.assessment_id == assessment_id)

        by_severity = {sev.value: 0 for sev in FindingSeverity}
        by_status = {st.value: 0 for st in FindingStatus}
        by_priority = {pr.value: 0 for pr in RiskPriority}

        for sev, cnt in self.db.execute(
            select(Finding.severity, func.count()).where(*filters).group_by(Finding.severity)
        ).all():
            by_severity[sev.value] = int(cnt)

        for st, cnt in self.db.execute(
            select(Finding.status, func.count()).where(*filters).group_by(Finding.status)
        ).all():
            by_status[st.value] = int(cnt)

        for pr, cnt in self.db.execute(
            select(Finding.risk_priority, func.count())
            .where(*filters)
            .group_by(Finding.risk_priority)
        ).all():
            by_priority[pr.value] = int(cnt)

        total_findings = sum(by_severity.values())
        accepted_risk_count = by_status[FindingStatus.ACCEPTED_RISK.value]

        ev_stmt = (
            select(func.count())
            .select_from(FindingEvidence)
            .join(Finding, FindingEvidence.finding_id == Finding.id)
            .where(*filters)
        )
        total_evidence = int(self.db.scalar(ev_stmt) or 0)
        return (
            total_findings,
            total_evidence,
            accepted_risk_count,
            by_severity,
            by_status,
            by_priority,
        )
