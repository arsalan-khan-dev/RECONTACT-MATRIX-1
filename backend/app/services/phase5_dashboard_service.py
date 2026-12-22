"""Dashboard service for database-derived Phase 5 metrics."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.phase5 import DashboardFilters, DashboardSummaryRead


class DashboardService:
    def __init__(self, db: Session, workspace_id: UUID | None = None) -> None:
        self.workspace_id = workspace_id
        self.repo = DashboardRepository(db)

    def summary(self, filters: DashboardFilters) -> DashboardSummaryRead:
        data = self.repo.summary(
            workspace_id=self.workspace_id,
            date_from=filters.date_from,
            date_to=filters.date_to,
            target_id=filters.target_id,
            assessment_type=filters.assessment_type,
            assessment_status=filters.assessment_status,
            finding_status=filters.finding_status,
            finding_severity=filters.finding_severity,
            origin=filters.origin,
        )
        return DashboardSummaryRead.model_validate(data)
