"""Phase 5 assessment history, snapshot, and comparison APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.assessment import Assessment, AssessmentStatus
from app.models.assessment_history import (
    AssessmentComparison,
    AssessmentFindingSnapshot,
    AssessmentSnapshot,
)
from app.models.user import User, UserRole
from app.schemas.phase5 import (
    AssessmentComparisonCreate,
    AssessmentComparisonRead,
    AssessmentHistoryRead,
    AssessmentSnapshotDetailRead,
    AssessmentSnapshotRead,
    PaginatedAssessmentHistory,
    SnapshotFindingRead,
)
from app.services.audit_service import AuditService
from app.services.phase5_comparison_service import ComparisonService

router = APIRouter(tags=["assessment-history"])
_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)


def _comparison_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> ComparisonService:
    return ComparisonService(db, audit_service, workspace_id=workspace.workspace_id)


@router.get("/assessments/history", response_model=PaginatedAssessmentHistory)
def assessment_history(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[AssessmentStatus | None, Query(alias="status")] = None,
    target_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedAssessmentHistory:
    filters = [Assessment.workspace_id == workspace.workspace_id]
    if status_filter:
        filters.append(Assessment.status == status_filter)
    if target_id:
        filters.append(Assessment.target_id == target_id)
    if search:
        filters.append(Assessment.name.ilike(f"%{search.strip()}%"))
    total = int(db.scalar(select(func.count()).select_from(Assessment).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(Assessment)
            .where(*filters)
            .order_by(Assessment.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    items = []
    for row in rows:
        snapshot_count = int(
            db.scalar(
                select(func.count())
                .select_from(AssessmentSnapshot)
                .where(AssessmentSnapshot.assessment_id == row.id)
            )
            or 0
        )
        items.append(
            AssessmentHistoryRead(
                id=row.id,
                name=row.name,
                assessment_type=row.assessment_type.value,
                status=row.status.value,
                target_id=row.target_id,
                target_name=row.target.name,
                created_at=row.created_at,
                started_at=row.started_at,
                completed_at=row.completed_at,
                cancelled_at=row.cancelled_at,
                snapshot_count=snapshot_count,
            )
        )
    return PaginatedAssessmentHistory(items=items, total=total, limit=limit, offset=offset)


@router.get("/assessments/{assessment_id}/snapshots", response_model=list[AssessmentSnapshotRead])
def list_assessment_snapshots(
    assessment_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ComparisonService, Depends(_comparison_service)],
) -> list[AssessmentSnapshotRead]:
    return [
        AssessmentSnapshotRead.model_validate(row) for row in service.list_snapshots(assessment_id)
    ]


@router.get("/assessment-snapshots/{snapshot_id}", response_model=AssessmentSnapshotDetailRead)
def get_assessment_snapshot(
    snapshot_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentSnapshotDetailRead:
    snapshot = db.scalar(
        select(AssessmentSnapshot).where(
            AssessmentSnapshot.id == snapshot_id,
            AssessmentSnapshot.workspace_id == workspace.workspace_id,
        )
    )
    if snapshot is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Snapshot not found.")
    findings = list(
        db.scalars(
            select(AssessmentFindingSnapshot)
            .where(
                AssessmentFindingSnapshot.assessment_snapshot_id == snapshot_id,
                AssessmentFindingSnapshot.workspace_id == workspace.workspace_id,
            )
            .order_by(AssessmentFindingSnapshot.fingerprint)
        ).all()
    )
    base = AssessmentSnapshotRead.model_validate(snapshot)
    return AssessmentSnapshotDetailRead(
        **base.model_dump(),
        findings=[
            SnapshotFindingRead(
                id=row.id,
                finding_id=row.finding_id,
                fingerprint=row.fingerprint,
                title=row.title,
                category=row.category,
                affected_component=row.affected_component,
                severity=row.severity,
                status=row.status,
                risk_priority=row.risk_priority,
                risk_score=row.risk_score,
                origin=row.origin,
                execution_mode=row.execution_mode,
                cvss_vector=row.cvss_vector,
                cvss_score=row.cvss_score,
                cvss_severity=row.cvss_severity,
                cvss_version=row.cvss_version,
                confidence=row.confidence,
                confidence_basis=row.confidence_basis,
                remediation_guidance=row.remediation_guidance,
                captured_at=row.captured_at,
            )
            for row in findings
        ],
    )


@router.get("/assessments/{assessment_id}/history")
def assessment_history_detail(
    assessment_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    assessment = db.scalar(
        select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.workspace_id == workspace.workspace_id,
        )
    )
    if assessment is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Assessment not found.")
    snapshots = list(
        db.scalars(
            select(AssessmentSnapshot)
            .where(
                AssessmentSnapshot.assessment_id == assessment_id,
                AssessmentSnapshot.workspace_id == workspace.workspace_id,
            )
            .order_by(AssessmentSnapshot.captured_at.desc())
        ).all()
    )
    return {
        "assessment": AssessmentHistoryRead(
            id=assessment.id,
            name=assessment.name,
            assessment_type=assessment.assessment_type.value,
            status=assessment.status.value,
            target_id=assessment.target_id,
            target_name=assessment.target.name,
            created_at=assessment.created_at,
            started_at=assessment.started_at,
            completed_at=assessment.completed_at,
            cancelled_at=assessment.cancelled_at,
            snapshot_count=len(snapshots),
        ).model_dump(mode="json"),
        "timeline": [
            {
                "snapshot_id": str(snapshot.id),
                "captured_at": snapshot.captured_at,
                "status": snapshot.assessment_status,
                "source_hash": snapshot.source_hash,
            }
            for snapshot in snapshots
        ],
    }


@router.post("/assessments/compare", response_model=AssessmentComparisonRead)
def compare_assessments(
    payload: AssessmentComparisonCreate,
    actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ComparisonService, Depends(_comparison_service)],
) -> AssessmentComparisonRead:
    return service.compare(payload, actor)


@router.get("/assessment-comparisons/{comparison_id}", response_model=AssessmentComparisonRead)
def get_comparison(
    comparison_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentComparisonRead:
    row = db.scalar(
        select(AssessmentComparison).where(
            AssessmentComparison.id == comparison_id,
            AssessmentComparison.workspace_id == workspace.workspace_id,
        )
    )
    if row is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Comparison not found.")
    return AssessmentComparisonRead(
        id=row.id,
        baseline_assessment_id=row.baseline_assessment_id,
        current_assessment_id=row.current_assessment_id,
        baseline_snapshot_id=row.baseline_snapshot_id,
        current_snapshot_id=row.current_snapshot_id,
        result_payload=row.result_payload,
        result_hash=row.result_hash,
        calculated_at=row.calculated_at,
    )
