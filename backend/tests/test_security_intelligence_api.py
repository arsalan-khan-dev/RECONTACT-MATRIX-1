"""PostgreSQL API tests for Phase 4 provenance and record-only intelligence."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Finding,
    FindingEvidence,
    FindingImportBatch,
    FindingOrigin,
    FindingReviewItem,
    FindingScoreAssessment,
    FindingSource,
)
from tests.test_findings_and_evidence_api import _seed_assessment

_VECTOR = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"


def _record(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "source_record_id": "fixture-001",
        "title": "Synthetic access-control issue",
        "category": "access_control",
        "severity": "high",
        "affected_component": "fixture API route",
        "description": "A sanitized structured fixture finding for testing.",
        "remediation_guidance": "Review the authorization policy and record the fix.",
        "confidence": "firm",
        "confidence_basis": "Two independent synthetic fixture records agree.",
        "cvss_vector": _VECTOR,
    }
    record.update(overrides)
    return record


def test_authorized_import_provenance_deduplication_scores_and_audit(
    pg_client: TestClient, pg_session: Session
) -> None:
    assessment, admin_token, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="IntelligenceImport"
    )
    headers = {"Authorization": f"Bearer {analyst_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    created_auth = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/authorizations",
        json={
            "authorization_reference": "AUTH-TEST-100",
            "authorized_party": "Example Security Team",
            "purpose": "Authorized record import test",
            "authorized_hostnames": ["Example.COM"],
            "evidence_metadata": {
                "type": "authorization_letter",
                "sha256": "a" * 64,
            },
            "valid_from": datetime.now(UTC).isoformat(),
            "valid_until": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    assert created_auth.status_code == 201
    authorization_id = created_auth.json()["id"]

    approved = pg_client.post(
        f"/api/v1/authorizations/{authorization_id}/review",
        json={
            "decision": "approve",
            "ownership_verification": "verified",
            "review_note": "Verified organization approval.",
        },
        headers=admin_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["authorized_hostnames"] == ["example.com"]
    assert approved.json()["ownership_verification_status"] == "verified"

    admin_created_auth = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/authorizations",
        json={
            "authorization_reference": "AUTH-SELF-REVIEW",
            "authorized_party": "Example Security Team",
            "purpose": "Self-review prevention test",
            "authorized_hostnames": ["example.com"],
            "evidence_metadata": {"type": "domain_control"},
            "valid_from": datetime.now(UTC).isoformat(),
            "valid_until": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        },
        headers=admin_headers,
    )
    assert admin_created_auth.status_code == 403
    analyst_created_auth = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/authorizations",
        json={
            "authorization_reference": "AUTH-ANALYST-MAKER",
            "authorized_party": "Example Security Team",
            "purpose": "Independent review enforcement test",
            "authorized_hostnames": ["example.com"],
            "evidence_metadata": {"type": "domain_control"},
            "valid_from": datetime.now(UTC).isoformat(),
            "valid_until": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    assert analyst_created_auth.status_code == 201
    self_review = pg_client.post(
        f"/api/v1/authorizations/{analyst_created_auth.json()['id']}/review",
        json={
            "decision": "approve",
            "ownership_verification": "verified",
            "review_note": "Must not approve own record.",
        },
        headers=headers,
    )
    assert self_review.status_code == 403
    revoked = pg_client.post(
        f"/api/v1/authorizations/{analyst_created_auth.json()['id']}/revoke",
        json={"reason": "The authorization record is no longer valid."},
        headers=admin_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    revoked_import = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "authorized_import",
            "authorization_id": analyst_created_auth.json()["id"],
            "source_name": "revoked-source",
            "records": [_record()],
        },
        headers=headers,
    )
    assert revoked_import.status_code == 409

    denied_viewer_import = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "synthetic_fixture",
            "source_name": "viewer-source",
            "records": [_record()],
        },
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert denied_viewer_import.status_code == 403

    payload = {
        "assessment_id": str(assessment.id),
        "origin": "authorized_import",
        "authorization_id": authorization_id,
        "source_name": "approved-fixture-adapter",
        "records": [
            _record(
                evidence=[
                    {
                        "evidence_reference": "import-note-1",
                        "evidence_type": "configuration_note",
                        "description": "Sanitized imported configuration metadata.",
                        "generate_integrity_hash": True,
                    }
                ]
            )
        ],
    }
    imported = pg_client.post("/api/v1/finding-import-batches", json=payload, headers=headers)
    assert imported.status_code == 201
    assert imported.json()["created_count"] == 1
    finding_id = pg_session.scalar(select(Finding.id).where(Finding.assessment_id == assessment.id))
    finding = pg_session.get(Finding, finding_id)
    assert finding is not None
    assert finding.origin == FindingOrigin.AUTHORIZED_IMPORT
    evidence = pg_session.scalar(
        select(FindingEvidence).where(FindingEvidence.finding_id == finding_id)
    )
    assert evidence is not None
    assert evidence.origin == "authorized_import"
    assert evidence.integrity_hash is not None
    assert len(evidence.integrity_hash) == 64

    repeated = pg_client.post("/api/v1/finding-import-batches", json=payload, headers=headers)
    assert repeated.status_code == 201
    assert repeated.json()["created_count"] == 0
    assert repeated.json()["linked_count"] == 1
    assert (
        len(
            list(
                pg_session.scalars(
                    select(FindingSource).where(FindingSource.finding_id == finding_id)
                )
            )
        )
        == 1
    )
    changed_source = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            **payload,
            "records": [
                _record(
                    title="Different identity with reused source ID",
                    evidence=[
                        {
                            "evidence_reference": "import-note-1",
                            "evidence_type": "configuration_note",
                            "description": "Sanitized imported configuration metadata.",
                            "generate_integrity_hash": True,
                        }
                    ],
                )
            ],
        },
        headers=headers,
    )
    assert changed_source.status_code == 409
    assert (
        pg_session.scalar(
            select(FindingImportBatch.id).where(FindingImportBatch.assessment_id == assessment.id)
        )
        is not None
    )
    assert (
        len(
            list(
                pg_session.scalars(
                    select(FindingImportBatch).where(
                        FindingImportBatch.assessment_id == assessment.id
                    )
                )
            )
        )
        == 2
    )
    authorization_audit = list(
        pg_session.scalars(
            select(AuditLog).where(
                AuditLog.event_type.in_(
                    (
                        "authorization_record.created",
                        "authorization_record.reviewed",
                        "authorization_record.revoked",
                    )
                )
            )
        )
    )
    assert authorization_audit
    for event in authorization_audit:
        assert "evidence_metadata" not in event.metadata_payload
        assert "sha256" not in event.metadata_payload
        assert "example.com" not in str(event.metadata_payload)

    duplicate_ids = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            **payload,
            "source_name": "duplicate-identifiers",
            "records": [
                _record(source_record_id="same-id"),
                _record(source_record_id="same-id", title="Second record"),
            ],
        },
        headers=headers,
    )
    assert duplicate_ids.status_code == 422
    confidence_without_score = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            **payload,
            "source_name": "missing-score",
            "records": [
                _record(
                    source_record_id="missing-score",
                    confidence="firm",
                    cvss_vector=None,
                )
            ],
        },
        headers=headers,
    )
    assert confidence_without_score.status_code == 422

    duplicate_source_id = _record(source_record_id="fixture-002")
    linked = pg_client.post(
        "/api/v1/finding-import-batches",
        json={**payload, "source_name": "another-source", "records": [duplicate_source_id]},
        headers=headers,
    )
    assert linked.status_code == 201
    assert linked.json()["created_count"] == 0
    assert linked.json()["linked_count"] == 1

    scores = pg_client.get(
        f"/api/v1/findings/{finding_id}/scores",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert scores.status_code == 200
    assert scores.json()[0]["cvss_score"] == 9.8
    assert scores.json()[0]["cvss_severity"] == "critical"

    raw_http = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            **payload,
            "source_name": "raw-http",
            "records": [_record(description="GET /private HTTP/1.1\nHost: example.invalid")],
        },
        headers=headers,
    )
    assert raw_http.status_code == 422
    raw_http2 = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            **payload,
            "source_name": "raw-http2",
            "records": [_record(description="POST /resource HTTP/2")],
        },
        headers=headers,
    )
    assert raw_http2.status_code == 422

    audit = list(
        pg_session.scalars(
            select(AuditLog).where(AuditLog.event_type == "finding_import.completed")
        )
    )
    assert len(audit) == 3
    assert all("description" not in entry.metadata_payload for entry in audit)
    assert all("authorization_id" not in entry.metadata_payload for entry in audit)


def test_advisory_review_decision_and_rbac_are_record_only(
    pg_client: TestClient, pg_session: Session
) -> None:
    assessment, admin_token, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="IntelligenceReview"
    )
    headers = {"Authorization": f"Bearer {analyst_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    imported = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "synthetic_fixture",
            "source_name": "review-fixture",
            "records": [
                _record(
                    evidence=[
                        {
                            "evidence_reference": "review-evidence",
                            "evidence_type": "synthetic_observation",
                            "description": "Sanitized synthetic evidence for reviewer scoring.",
                        }
                    ]
                )
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 201
    finding_id = pg_session.scalar(select(Finding.id).where(Finding.assessment_id == assessment.id))
    assert finding_id is not None

    pg_client.app.state.settings.APP_ENV = "production"
    production_unconfigured = pg_client.post(
        f"/api/v1/findings/{finding_id}/intelligence-runs", headers=headers
    )
    assert production_unconfigured.status_code == 503
    pg_client.app.state.settings.APP_ENV = "test"

    viewer_denied_score = pg_client.post(
        f"/api/v1/findings/{finding_id}/scores",
        json={
            "vector": _VECTOR,
            "confidence": "tentative",
            "confidence_basis": "Viewer must not add score records.",
        },
        headers=viewer_headers,
    )
    assert viewer_denied_score.status_code == 403

    analyst_confirmed_score = pg_client.post(
        f"/api/v1/findings/{finding_id}/scores",
        json={
            "vector": _VECTOR,
            "confidence": "confirmed",
            "confidence_basis": "Restricted confidence level test.",
        },
        headers=headers,
    )
    assert analyst_confirmed_score.status_code == 403
    assert (
        pg_session.scalar(
            select(FindingScoreAssessment.id).where(FindingScoreAssessment.finding_id == finding_id)
        )
        is not None
    )
    admin_confirmed_score = pg_client.post(
        f"/api/v1/findings/{finding_id}/scores",
        json={
            "vector": _VECTOR,
            "confidence": "confirmed",
            "confidence_basis": "Evidence metadata attached and reviewed.",
        },
        headers=admin_headers,
    )
    assert admin_confirmed_score.status_code == 201

    run_response = pg_client.post(
        f"/api/v1/findings/{finding_id}/intelligence-runs", headers=headers
    )
    assert run_response.status_code == 201
    assert run_response.json()["is_advisory"] is True
    assert run_response.json()["provider"] == "local-rule-based-advisory-v1"

    item_response = pg_client.post(
        f"/api/v1/findings/{finding_id}/review-items",
        json={
            "recommendation_type": "manual_review",
            "summary": "Review the normalized finding and its evidence.",
            "intelligence_run_id": run_response.json()["id"],
        },
        headers=headers,
    )
    assert item_response.status_code == 201
    item_id = item_response.json()["id"]
    assert pg_client.get("/api/v1/review-items", headers=viewer_headers).status_code == 200
    denied_decision = pg_client.post(
        f"/api/v1/review-items/{item_id}/decision",
        json={"decision": "approve", "rationale": "Viewer cannot approve records."},
        headers=viewer_headers,
    )
    assert denied_decision.status_code == 403

    decision = pg_client.post(
        f"/api/v1/review-items/{item_id}/decision",
        json={"decision": "approve", "rationale": "Reviewed and approved for tracking."},
        headers=admin_headers,
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["reviewed_by"]
    assert pg_session.get(FindingReviewItem, item_id) is not None


def test_analyst_can_confirm_only_informational_imports(
    pg_client: TestClient, pg_session: Session
) -> None:
    assessment, admin_token, analyst_token, _viewer_token = _seed_assessment(
        pg_session, name="ConfirmedInformationalImport"
    )
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    created_auth = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/authorizations",
        json={
            "authorization_reference": "AUTH-INFO-TEST",
            "authorized_party": "Example Security Team",
            "purpose": "Informational observation import test",
            "authorized_hostnames": ["example.com"],
            "evidence_metadata": {"type": "authorization_letter"},
            "valid_from": datetime.now(UTC).isoformat(),
            "valid_until": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        },
        headers=analyst_headers,
    )
    assert created_auth.status_code == 201
    approved_auth = pg_client.post(
        f"/api/v1/authorizations/{created_auth.json()['id']}/review",
        json={
            "decision": "approve",
            "ownership_verification": "verified",
            "review_note": "Verified authorization for informational import.",
        },
        headers=admin_headers,
    )
    assert approved_auth.status_code == 200

    confirmed_info = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "authorized_import",
            "authorization_id": created_auth.json()["id"],
            "source_name": "confirmed-informational-observation",
            "records": [
                _record(
                    source_record_id="confirmed-info",
                    title="HTTPS header was observed",
                    category="security_configuration",
                    severity="info",
                    confidence="confirmed",
                    confidence_basis="Directly observed in the approved fixture response.",
                    cvss_vector=None,
                    evidence=[
                        {
                            "evidence_reference": "confirmed-info-evidence",
                            "evidence_type": "configuration_note",
                            "description": "Sanitized informational configuration observation.",
                        }
                    ],
                )
            ],
        },
        headers=analyst_headers,
    )
    assert confirmed_info.status_code == 201

    informational_cvss = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "authorized_import",
            "authorization_id": created_auth.json()["id"],
            "source_name": "informational-cvss-rejected",
            "records": [
                _record(
                    source_record_id="info-with-cvss",
                    title="Informational record with invalid score",
                    category="security_configuration",
                    severity="info",
                    confidence="confirmed",
                    confidence_basis="Directly observed in the approved fixture response.",
                    cvss_vector=_VECTOR,
                    evidence=[
                        {
                            "evidence_reference": "info-with-cvss-evidence",
                            "evidence_type": "configuration_note",
                            "description": "Sanitized informational configuration observation.",
                        }
                    ],
                )
            ],
        },
        headers=analyst_headers,
    )
    assert informational_cvss.status_code == 422

    confirmed_vulnerability = pg_client.post(
        "/api/v1/finding-import-batches",
        json={
            "assessment_id": str(assessment.id),
            "origin": "authorized_import",
            "authorization_id": created_auth.json()["id"],
            "source_name": "analyst-confirmed-vulnerability",
            "records": [
                _record(
                    source_record_id="confirmed-vulnerability",
                    confidence="confirmed",
                    evidence=[
                        {
                            "evidence_reference": "confirmed-vulnerability-evidence",
                            "evidence_type": "configuration_note",
                            "description": "Sanitized vulnerability evidence metadata.",
                        }
                    ],
                )
            ],
        },
        headers=analyst_headers,
    )
    assert confirmed_vulnerability.status_code == 403
