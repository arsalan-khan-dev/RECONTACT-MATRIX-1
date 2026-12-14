"""Phase 5 contract and migration-chain preparation tests."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db import session as db_session
from app.models.assessment_history import AssessmentSnapshot
from app.models.reporting import ReportRecord
from app.models.user import UserRole
from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.phase5 import (
    AssessmentComparisonCreate,
    AssessmentSnapshotRead,
    DashboardFilters,
    ReportCreate,
    ReportRead,
)
from app.services.report_storage import ReportArtifactStore
from tests.test_targets_api import _make_user_token


def test_dashboard_filter_rejects_naive_range() -> None:
    try:
        DashboardFilters(date_from="2026-12-01T00:00:00")
    except Exception:
        assert True
    else:
        raise AssertionError("Naive dashboard date was accepted.")


def test_comparison_defaults_to_same_target_enforcement_and_no_persist() -> None:
    payload = AssessmentComparisonCreate(
        baseline_assessment_id="00000000-0000-0000-0000-000000000001",
        current_assessment_id="00000000-0000-0000-0000-000000000002",
    )
    assert payload.allow_cross_target is False
    assert payload.persist is False


def test_report_contract_is_allowlisted() -> None:
    payload = ReportCreate(
        report_type="full",
        format="json",
        snapshot_id="00000000-0000-0000-0000-000000000003",
    )
    assert payload.report_type == "full"
    assert payload.format == "json"


def test_report_read_serializes_orm_record() -> None:
    report_id = uuid4()
    created_at = datetime.now(UTC)
    record = ReportRecord(
        id=report_id,
        assessment_id=uuid4(),
        snapshot_id=uuid4(),
        report_type="full",
        format="html",
        template_version="1.0",
        status="completed",
        parameters_payload={"report_type": "full", "format": "html"},
        canonical_payload_hash="a" * 64,
        created_by=uuid4(),
        created_at=created_at,
        completed_at=created_at,
        expires_at=None,
    )

    assert ReportRead.model_validate(record).id == report_id


def test_assessment_snapshot_read_serializes_orm_record() -> None:
    snapshot_id = uuid4()
    created_at = datetime.now(UTC)
    record = AssessmentSnapshot(
        id=snapshot_id,
        assessment_id=uuid4(),
        snapshot_version=1,
        captured_at=created_at,
        assessment_status="completed",
        assessment_type="hybrid",
        target_id=uuid4(),
        scope_policy_id=uuid4(),
        scope_policy_version=1,
        aggregate_payload={},
        timeline_payload={},
        source_hash="b" * 64,
        created_by=uuid4(),
        created_at=created_at,
        updated_at=created_at,
    )

    assert AssessmentSnapshotRead.model_validate(record).id == snapshot_id


def test_assessment_history_route_is_not_captured_by_assessment_id(
    pg_client: TestClient, pg_session: Session
) -> None:
    _, admin_token = _make_user_token(
        pg_session, email="phase5-history-admin@recontact.dev", role=UserRole.ADMIN
    )

    response = pg_client.get(
        "/api/v1/assessments/history?limit=50",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 50, "offset": 0}


def test_dashboard_rejects_invalid_enum_filters() -> None:
    try:
        DashboardFilters(assessment_status="bogus")
    except ValidationError:
        pass
    else:
        raise AssertionError("Invalid dashboard enum filter was accepted.")


def test_dashboard_trends_execute_on_empty_postgresql_tables(pg_session) -> None:
    repository = DashboardRepository(pg_session)
    for granularity in ("day", "week", "month"):
        assert repository.trends(
            granularity=granularity,
            date_from=None,
            date_to=None,
        ) == []


def test_malformed_redis_url_reports_unhealthy(monkeypatch) -> None:
    class MalformedRedis:
        @classmethod
        def from_url(cls, *_args, **_kwargs):
            raise ValueError("Malformed Redis URL")

    monkeypatch.setattr(db_session.Redis, "from_url", MalformedRedis.from_url)
    assert db_session.check_redis_health() is False


def test_report_artifact_store_round_trip_and_cleanup(tmp_path: Path) -> None:
    root = tmp_path / "p0-report-store-test"
    store = ReportArtifactStore(str(root))
    report_id = UUID("00000000-0000-0000-0000-000000000123")
    workspace_id = UUID("00000000-0000-0000-0000-000000000124")
    key = store.save(
        report_id,
        b"persistent-report-artifact",
        "application/json",
        workspace_id=workspace_id,
    )
    assert key.startswith(f"{workspace_id}/{report_id}/")
    assert store.load(key) == b"persistent-report-artifact"
    store.delete(key)
    assert not (root / str(report_id)).exists()
    root.rmdir()
