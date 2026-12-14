"""Database-derived Phase 5 dashboard APIs."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.security_intelligence import FindingScoreAssessment
from app.models.user import User, UserRole
from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.phase5 import (
    DashboardFilters,
    DashboardSummaryRead,
    DashboardTrendsRead,
    PaginatedRecentAssessments,
    PaginatedRecentFindings,
    RecentFindingRead,
    RemediationProgressRead,
    TrendPointRead,
)
from app.services.phase5_dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)


@router.get("/summary", response_model=DashboardSummaryRead)
def dashboard_summary(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    target_id: Annotated[str | None, Query()] = None,
    assessment_type: Annotated[str | None, Query()] = None,
    assessment_status: Annotated[str | None, Query()] = None,
    finding_status: Annotated[str | None, Query()] = None,
    finding_severity: Annotated[str | None, Query()] = None,
    origin: Annotated[str | None, Query()] = None,
) -> DashboardSummaryRead:
    payload: dict[str, object] = {
        "date_from": date_from,
        "date_to": date_to,
        "target_id": target_id,
        "assessment_type": assessment_type,
        "assessment_status": assessment_status,
        "finding_status": finding_status,
        "finding_severity": finding_severity,
        "origin": origin,
    }
    filters = DashboardFilters.model_validate(payload)
    return DashboardService(db, workspace_id=workspace.workspace_id).summary(filters)


@router.get("/recent-assessments", response_model=PaginatedRecentAssessments)
def recent_assessments(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedRecentAssessments:
    rows, total = DashboardRepository(db).recent_assessments(
        limit,
        offset,
        workspace_id=workspace.workspace_id,
    )
    return PaginatedRecentAssessments(
        items=[
            {
                "id": row.id,
                "name": row.name,
                "assessment_type": row.assessment_type.value,
                "status": row.status.value,
                "target_id": row.target_id,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
                "completed_at": row.completed_at,
            }
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/recent-findings", response_model=PaginatedRecentFindings)
def recent_findings(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedRecentFindings:
    rows, total = DashboardRepository(db).recent_findings(
        limit,
        offset,
        workspace_id=workspace.workspace_id,
    )
    items: list[RecentFindingRead] = []
    for row in rows:
        score = db.scalar(
            select(FindingScoreAssessment)
            .where(FindingScoreAssessment.finding_id == row.id)
            .order_by(FindingScoreAssessment.created_at.desc(), FindingScoreAssessment.id.desc())
            .limit(1)
        )
        items.append(
            RecentFindingRead(
                id=row.id,
                assessment_id=row.assessment_id,
                title=row.title,
                category=row.category,
                severity=row.severity.value,
                status=row.status.value,
                origin=row.origin.value,
                cvss_score=score.cvss_score if score else None,
                confidence=score.confidence.value if score else None,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
    return PaginatedRecentFindings(items=items, total=total, limit=limit, offset=offset)


@router.get("/remediation-progress", response_model=RemediationProgressRead)
def remediation_progress(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
) -> RemediationProgressRead:
    summary = DashboardService(db, workspace_id=workspace.workspace_id).summary(DashboardFilters())
    progress = summary.remediation_progress
    total = summary.total_findings
    resolved = progress.remediated + progress.false_positive + progress.accepted_risk
    return RemediationProgressRead(
        open=progress.open,
        triaged=progress.triaged,
        remediated=progress.remediated,
        false_positive=progress.false_positive,
        accepted_risk=progress.accepted_risk,
        remediation_rate=round(resolved / total * 100, 2) if total else 0.0,
    )


@router.get("/trends", response_model=DashboardTrendsRead)
def dashboard_trends(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    granularity: Annotated[str, Query(pattern="^(day|week|month)$")] = "month",
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
) -> DashboardTrendsRead:
    filters = DashboardFilters(date_from=date_from, date_to=date_to)
    rows = DashboardRepository(db).trends(
        granularity=granularity,
        date_from=filters.date_from,
        date_to=filters.date_to,
        workspace_id=workspace.workspace_id,
    )
    items = [TrendPointRead.model_validate(row) for row in rows]
    return DashboardTrendsRead(granularity=granularity, items=items)
