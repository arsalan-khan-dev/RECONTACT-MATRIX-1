"""API tests for data-only synthetic assessment profiles and finding fixtures."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assessment,
    AssessmentStatus,
    AssessmentType,
    AuditLog,
    Finding,
    FindingStatus,
    User,
    UserRole,
)
from tests.test_assessments_api import _seed_ready_target_and_policy
from tests.test_targets_api import _make_user_token


def _seed_assessment(
    db: Session,
    *,
    name: str,
    assessment_type: AssessmentType = AssessmentType.WEB,
    status: AssessmentStatus = AssessmentStatus.DRAFT,
) -> tuple[Assessment, User, str, str]:
    analyst, analyst_token = _make_user_token(
        db, email=f"profile-analyst-{name.lower()}@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        db, email=f"profile-viewer-{name.lower()}@recontact.dev", role=UserRole.VIEWER
    )
    target, policy = _seed_ready_target_and_policy(db, name=f"Profile-Target-{name}")
    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name=name,
        assessment_type=assessment_type,
        status=status,
        created_by=analyst.id,
    )
    db.add(assessment)
    db.flush()
    return assessment, analyst, analyst_token, viewer_token


def test_catalog_is_authenticated_read_only_and_marks_all_entries_synthetic(
    pg_client: TestClient, pg_session: Session
) -> None:
    _, _, _, viewer_token = _seed_assessment(pg_session, name="Catalog")

    assert pg_client.get("/api/v1/synthetic-profiles").status_code == 401
    response = pg_client.get(
        "/api/v1/synthetic-profiles",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["catalog_version"]
    assert {profile["profile_id"] for profile in body["profiles"]} >= {
        "web-app-basics",
        "api-contract-basics",
        "hybrid-governance-basics",
    }
    assert all(profile["execution_mode"] == "fixture_only" for profile in body["profiles"])
    assert all(
        fixture["origin"] == "synthetic_fixture"
        for profile in body["profiles"]
        for fixture in profile["fixtures"]
    )


def test_profile_application_is_idempotent_provenance_preserving_and_reviewable(
    pg_client: TestClient, pg_session: Session
) -> None:
    assessment, analyst, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="Apply"
    )
    endpoint = f"/api/v1/assessments/{assessment.id}/synthetic-profiles/apply"
    headers = {"Authorization": f"Bearer {analyst_token}"}

    applied = pg_client.post(
        endpoint,
        json={"profile_id": "web-app-basics"},
        headers=headers,
    )
    assert applied.status_code == 201, applied.text
    body = applied.json()
    assert body["profile_id"] == "web-app-basics"
    assert body["created_count"] == body["fixture_count"] == 3
    assert len(body["findings"]) == 3
    first = body["findings"][0]
    assert first["origin"] == "synthetic_fixture"
    assert first["source_profile_id"] == "web-app-basics"
    assert first["source_fixture_id"]
    assert first["source_fixture_version"] == "1.0"
    assert first["status"] == "open"

    replay = pg_client.post(
        endpoint,
        json={"profile_id": "web-app-basics"},
        headers=headers,
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["created_count"] == 0
    assert {item["id"] for item in replay.json()["findings"]} == {
        item["id"] for item in body["findings"]
    }
    stored = list(
        pg_session.scalars(
            select(Finding).where(
                Finding.assessment_id == assessment.id,
                Finding.source_profile_id == "web-app-basics",
            )
        ).all()
    )
    assert len(stored) == 3

    finding_id = first["id"]
    triaged = pg_client.post(
        f"/api/v1/findings/{finding_id}/status",
        json={"status": "triaged"},
        headers=headers,
    )
    assert triaged.status_code == 200
    assert triaged.json()["status"] == FindingStatus.TRIAGED.value
    detail = pg_client.get(
        f"/api/v1/findings/{finding_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["source_profile_id"] == "web-app-basics"
    assert detail.json()["source_fixture_id"] == first["source_fixture_id"]
    assert detail.json()["source_fixture_version"] == "1.0"

    audits = list(
        pg_session.scalars(
            select(AuditLog).where(
                AuditLog.event_type == "assessment.synthetic_fixtures_applied",
                AuditLog.resource_id == str(assessment.id),
            )
        ).all()
    )
    assert len(audits) == 2
    assert all(audit.actor_id == analyst.id for audit in audits)
    assert any(
        audit.metadata_payload["mode"] == "fixture_catalog_only"
        and audit.metadata_payload["created_count"] == 0
        for audit in audits
    )


def test_profile_application_enforces_role_type_fixture_and_lifecycle_guards(
    pg_client: TestClient, pg_session: Session
) -> None:
    assessment, _, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="Guards", assessment_type=AssessmentType.API
    )
    endpoint = f"/api/v1/assessments/{assessment.id}/synthetic-profiles/apply"

    denied = pg_client.post(
        endpoint,
        json={"profile_id": "api-contract-basics"},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert denied.status_code == 403

    incompatible = pg_client.post(
        endpoint,
        json={"profile_id": "web-app-basics"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert incompatible.status_code == 409
    assert incompatible.json()["error"]["code"] == "profile_assessment_type_mismatch"

    invalid_fixture = pg_client.post(
        endpoint,
        json={"profile_id": "api-contract-basics", "fixture_ids": ["unknown-fixture"]},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert invalid_fixture.status_code == 422
    assert (
        pg_session.scalar(
            select(Finding).where(Finding.assessment_id == assessment.id)
        )
        is None
    )

    terminal_assessment, _, _, _ = _seed_assessment(
        pg_session,
        name="Terminal",
        assessment_type=AssessmentType.API,
        status=AssessmentStatus.COMPLETED,
    )
    terminal = pg_client.post(
        f"/api/v1/assessments/{terminal_assessment.id}/synthetic-profiles/apply",
        json={"profile_id": "api-contract-basics"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert terminal.status_code == 409
