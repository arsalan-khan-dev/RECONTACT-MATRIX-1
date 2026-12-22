"""Repository for Assessment persistence, filtering, and summary aggregation."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assessment import Assessment, AssessmentStatus, AssessmentType
from app.models.finding import Finding, FindingSeverity, FindingStatus
from app.models.finding_evidence import FindingEvidence


class AssessmentRepository:
    """Encapsulates PostgreSQL operations for Assessment records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, assessment_id: UUID, workspace_id: UUID | None = None) -> Assessment | None:
        """Fetch an assessment by primary key."""
        if workspace_id is None:
            return None
        stmt = select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_id_for_update(
        self,
        assessment_id: UUID,
        workspace_id: UUID | None = None,
    ) -> Assessment | None:
        if workspace_id is None:
            return None
        stmt = select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.workspace_id == workspace_id,
        ).with_for_update()
        return self.db.scalar(stmt)

    def list_assessments(
        self,
        *,
        workspace_id: UUID | None = None,
        target_id: UUID | None = None,
        status: AssessmentStatus | None = None,
        assessment_type: AssessmentType | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Assessment], int]:
        """Return filtered, paginated assessments ordered newest-first."""
        if workspace_id is None:
            return [], 0
        filters = [Assessment.workspace_id == workspace_id]
        if target_id is not None:
            filters.append(Assessment.target_id == target_id)
        if status is not None:
            filters.append(Assessment.status == status)
        if assessment_type is not None:
            filters.append(Assessment.assessment_type == assessment_type)
        if search:
            filters.append(Assessment.name.ilike(f"%{search.strip()}%"))

        total_stmt = select(func.count()).select_from(Assessment).where(*filters)
        total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Assessment)
            .where(*filters)
            .order_by(Assessment.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(items_stmt).all())
        return items, total

    def create(
        self,
        *,
        workspace_id: UUID,
        target_id: UUID,
        scope_policy_id: UUID,
        name: str,
        description: str | None,
        assessment_type: AssessmentType,
        notes: str | None,
        created_by: UUID,
    ) -> Assessment:
        """Insert a new draft Assessment pinned to an authorized target and scope policy."""
        assessment = Assessment(
            workspace_id=workspace_id,
            target_id=target_id,
            scope_policy_id=scope_policy_id,
            name=name,
            description=description,
            assessment_type=assessment_type,
            status=AssessmentStatus.DRAFT,
            notes=notes,
            created_by=created_by,
        )
        self.db.add(assessment)
        self.db.flush()
        return assessment

    def save(self, assessment: Assessment) -> Assessment:
        """Flush updates on an existing Assessment."""
        self.db.add(assessment)
        self.db.flush()
        return assessment

    def get_summary_counts(
        self, assessment_id: UUID
    ) -> tuple[int, int, dict[str, int], dict[str, int]]:
        """Aggregate synthetic finding and evidence counts for an assessment."""
        by_severity = {sev.value: 0 for sev in FindingSeverity}
        by_status = {st.value: 0 for st in FindingStatus}

        sev_rows = self.db.execute(
            select(Finding.severity, func.count())
            .where(Finding.assessment_id == assessment_id)
            .group_by(Finding.severity)
        ).all()
        for sev, count in sev_rows:
            by_severity[sev.value] = int(count)

        status_rows = self.db.execute(
            select(Finding.status, func.count())
            .where(Finding.assessment_id == assessment_id)
            .group_by(Finding.status)
        ).all()
        for st, count in status_rows:
            by_status[st.value] = int(count)

        total_findings = sum(by_severity.values())
        total_evidence = int(
            self.db.scalar(
                select(func.count())
                .select_from(FindingEvidence)
                .join(Finding, FindingEvidence.finding_id == Finding.id)
                .where(Finding.assessment_id == assessment_id)
            )
            or 0
        )
        return total_findings, total_evidence, by_severity, by_status
