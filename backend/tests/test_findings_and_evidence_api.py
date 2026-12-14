"""PostgreSQL API, RBAC, lifecycle, evidence, and risk-summary tests for Findings."""

from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assessment,
    AssessmentStatus,
    AssessmentType,
    AuditLog,
    AuditOutcome,
    EvidenceType,
    Finding,
    UserRole,
)
from app.services.evidence_service import compute_canonical_integrity_hash
from tests.test_assessments_api import _seed_ready_target_and_policy
from tests.test_targets_api import _make_user_token


def _seed_assessment(
    db: Session,
    *,
    name: str = "Synth-Assess",
    status: AssessmentStatus = AssessmentStatus.APPROVED,
) -> tuple[Assessment, str, str, str]:
    """Create target, policy, users, and an assessment in the requested state."""
    admin, admin_token = _make_user_token(
        db, email=f"f-admin-{name.lower()}@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        db, email=f"f-analyst-{name.lower()}@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        db, email=f"f-viewer-{name.lower()}@recontact.dev", role=UserRole.VIEWER
    )
    target, policy = _seed_ready_target_and_policy(db, name=f"Target-{name}")
    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name=name,
        assessment_type=AssessmentType.API,
        status=status,
        created_by=admin.id,
    )
    db.add(assessment)
    db.flush()
    return assessment, admin_token, analyst_token, viewer_token


def test_finding_crud_filtering_and_terminal_assessment_guard(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Verify finding creation, RBAC, validation, filtering, and terminal-state guard."""
    assessment, _, analyst_token, viewer_token = _seed_assessment(pg_session, name="CrudFlow")
    completed_assessment, _, _, _ = _seed_assessment(
        pg_session, name="CompletedFlow", status=AssessmentStatus.COMPLETED
    )
    cancelled_assessment, _, _, _ = _seed_assessment(
        pg_session, name="CancelledFlow", status=AssessmentStatus.CANCELLED
    )

    # Viewer cannot create finding (403)
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assessment.id}/findings",
            json={
                "title": "Viewer Denied Finding",
                "category": "Auth",
                "severity": "medium",
                "affected_component": "/rest/user/login",
                "description": "Synthetic viewer denial test case.",
                "remediation_guidance": "Enforce RBAC on finding creation.",
            },
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Out-of-range risk_score -> 422
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assessment.id}/findings",
            json={
                "title": "Invalid Score",
                "category": "Injection",
                "severity": "high",
                "risk_score": "11.5",
                "affected_component": "/rest/products/search",
                "description": "Synthetic out of bounds risk score test.",
                "remediation_guidance": "Clamp score between 0.0 and 10.0.",
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 422
    )

    invalid_severity = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Invalid Severity",
            "category": "Configuration",
            "severity": "blocker",
            "affected_component": "/rest/config",
            "description": "Synthetic invalid-severity validation case.",
            "remediation_guidance": "Choose an approved severity.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert invalid_severity.status_code == 422

    # Terminal (completed) assessment rejects new findings -> 409
    assert (
        pg_client.post(
            f"/api/v1/assessments/{completed_assessment.id}/findings",
            json={
                "title": "Terminal Assessment Finding",
                "category": "Injection",
                "severity": "low",
                "affected_component": "/rest/products",
                "description": "Should be rejected on completed assessment.",
                "remediation_guidance": "Reopen or create new assessment.",
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )
    assert (
        pg_client.post(
            f"/api/v1/assessments/{cancelled_assessment.id}/findings",
            json={
                "title": "Cancelled Assessment Finding",
                "category": "Injection",
                "severity": "low",
                "affected_component": "/rest/products",
                "description": "Should be rejected on cancelled assessment.",
                "remediation_guidance": "Create a new eligible assessment.",
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # Analyst creates two synthetic findings
    create_1 = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Synthetic SQLi in Search",
            "category": "Injection",
            "severity": "high",
            "risk_priority": "p1",
            "risk_score": "8.5",
            "affected_component": "/rest/products/search",
            "description": "Synthetic finding with Bearer secret-token-123 redacted.",
            "remediation_guidance": "Use parameterized queries.",
        },
        headers={
            "Authorization": f"Bearer {analyst_token}",
            "X-Request-ID": "finding-create-0001",
        },
    )
    assert create_1.status_code == 201, create_1.text
    f1 = create_1.json()
    persisted_finding = pg_session.get(Finding, UUID(f1["id"]))
    assert persisted_finding is not None
    assert persisted_finding.workspace_id == assessment.workspace_id
    assert f1["status"] == "open"
    assert "secret-token-123" not in f1["description"]
    assert "[REDACTED]" in f1["description"]

    create_2 = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Verbose Error Header",
            "category": "Misconfiguration",
            "severity": "low",
            "risk_priority": "p4",
            "risk_score": "2.0",
            "affected_component": "/rest/admin/config",
            "description": "Synthetic verbose server header disclosure.",
            "remediation_guidance": "Strip debug headers at gateway.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert create_2.status_code == 201, create_2.text

    # Viewer can list, filter, and read detail
    listed = pg_client.get(
        f"/api/v1/findings?assessment_id={assessment.id}&severity=high&search=Search",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == f1["id"]

    first_page = pg_client.get(
        f"/api/v1/findings?assessment_id={assessment.id}&limit=1&offset=0",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    page = pg_client.get(
        f"/api/v1/findings?assessment_id={assessment.id}&limit=1&offset=1",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert first_page.status_code == 200
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert len(page.json()["items"]) == 1
    assert page.json()["items"][0]["id"] != first_page.json()["items"][0]["id"]

    by_category = pg_client.get(
        f"/api/v1/findings?target_id={assessment.target_id}&category=misconfiguration",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert by_category.status_code == 200
    assert by_category.json()["total"] == 1

    detail = pg_client.get(
        f"/api/v1/findings/{f1['id']}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["evidence_items"] == []
    creation_audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "finding.created",
            AuditLog.resource_id == f1["id"],
        )
    )
    assert creation_audit is not None
    assert creation_audit.correlation_id == "finding-create-0001"
    assert "description" not in creation_audit.metadata_payload


def test_finding_transitions_severity_override_and_risk_acceptance(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Verify status state machine, admin-only severity override, and risk acceptance."""
    assessment, admin_token, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="RiskAcceptFlow"
    )
    f = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Synthetic Broken Access Control",
            "category": "AccessControl",
            "severity": "medium",
            "risk_priority": "p2",
            "risk_score": "6.5",
            "affected_component": "/rest/basket/1",
            "description": "Synthetic IDOR observation for governance test.",
            "remediation_guidance": "Verify ownership before returning basket.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    ).json()
    fid = f["id"]

    # Analyst cannot change severity (403 + finding.severity_change_denied)
    sev_denied = pg_client.patch(
        f"/api/v1/findings/{fid}",
        json={"severity": "critical"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert sev_denied.status_code == 403

    # Analyst CAN update non-severity metadata
    meta_ok = pg_client.patch(
        f"/api/v1/findings/{fid}",
        json={"title": "Synthetic IDOR in Basket API"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert meta_ok.status_code == 200
    assert meta_ok.json()["title"] == "Synthetic IDOR in Basket API"

    cleared_score = pg_client.patch(
        f"/api/v1/findings/{fid}",
        json={"risk_score": None},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert cleared_score.status_code == 200
    assert cleared_score.json()["risk_score"] is None

    # Admin CAN override severity
    sev_ok = pg_client.patch(
        f"/api/v1/findings/{fid}",
        json={"severity": "high"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sev_ok.status_code == 200
    assert sev_ok.json()["severity"] == "high"

    # Invalid direct transition open -> remediated (409)
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "remediated"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # open -> triaged -> remediated -> open -> triaged
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "triaged"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "remediated"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "open"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "triaged"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "false_positive"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "open"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "triaged"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )

    # Analyst cannot accept risk (403 + finding.risk_accept_denied)
    accept_denied = pg_client.post(
        f"/api/v1/findings/{fid}/status",
        json={
            "status": "accepted_risk",
            "risk_rationale": "Isolated lab compensating control active.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert accept_denied.status_code == 403
    viewer_accept_denied = pg_client.post(
        f"/api/v1/findings/{fid}/status",
        json={
            "status": "accepted_risk",
            "risk_rationale": "Viewer cannot accept this risk.",
        },
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert viewer_accept_denied.status_code == 403
    viewer_status_denied = pg_client.post(
        f"/api/v1/findings/{fid}/status",
        json={"status": "triaged"},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert viewer_status_denied.status_code == 403

    # Admin without >=10 char rationale -> 422
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "accepted_risk", "risk_rationale": "too short"},
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 422
    )

    invalid_priority = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Invalid Priority",
            "category": "Configuration",
            "severity": "high",
            "risk_priority": "p5",
            "affected_component": "/rest/config",
            "description": "Synthetic invalid-priority validation case.",
            "remediation_guidance": "Choose an approved risk priority.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert invalid_priority.status_code == 422

    # Admin accepts risk with valid rationale
    accepted = pg_client.post(
        f"/api/v1/findings/{fid}/status",
        json={
            "status": "accepted_risk",
            "risk_rationale": "Accepted baseline; password=secretvalue",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert accepted.status_code == 200
    acc_body = accepted.json()
    assert acc_body["status"] == "accepted_risk"
    assert acc_body["reviewed_by"] is not None
    assert acc_body["reviewed_at"] is not None
    assert "secretvalue" not in acc_body["risk_rationale"]

    acceptance_audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "finding.risk_accepted",
            AuditLog.resource_id == str(fid),
        )
    )
    assert acceptance_audit is not None
    assert "risk_rationale" not in acceptance_audit.metadata_payload
    assert "secretvalue" not in str(acceptance_audit.metadata_payload)

    risk_summary = pg_client.get(
        f"/api/v1/risk-summary?assessment_id={assessment.id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert risk_summary.status_code == 200
    assert risk_summary.json()["accepted_risk_count"] == 1
    assert risk_summary.json()["by_status"]["accepted_risk"] == 1

    # Terminal accepted_risk cannot reopen -> 409
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/status",
            json={"status": "open"},
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 409
    )

    denied_events = pg_session.scalars(
        select(AuditLog.event_type).where(
            AuditLog.outcome == AuditOutcome.DENIED,
            AuditLog.resource_id == str(fid),
        )
    ).all()
    assert "finding.severity_change_denied" in denied_events
    assert "finding.risk_accept_denied" in denied_events
    assert "finding.status_change_denied" in denied_events
    denied_acceptance = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "finding.risk_accept_denied",
            AuditLog.resource_id == str(fid),
        )
    )
    assert denied_acceptance is not None
    assert denied_acceptance.outcome == AuditOutcome.DENIED


def test_evidence_crud_hashing_and_risk_summary_aggregation(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Verify synthetic evidence metadata, canonical hashing, and risk summary SQL."""
    assessment, admin_token, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="EvidenceRiskFlow"
    )
    f = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/findings",
        json={
            "title": "Synthetic Missing Rate Limit",
            "category": "RateLimiting",
            "severity": "medium",
            "risk_priority": "p2",
            "risk_score": "5.0",
            "affected_component": "/rest/user/login",
            "description": "Synthetic rate-limit simulation finding.",
            "remediation_guidance": "Apply token-bucket throttling.",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    ).json()
    fid = f["id"]

    # Create synthetic evidence with sensitive pattern scrubbed
    ev_resp = pg_client.post(
        f"/api/v1/findings/{fid}/evidence",
        json={
            "evidence_reference": "EV-LAB-001",
            "evidence_type": "header_snapshot",
            "description": "Simulated trace password=supersecretvalue in sample.",
            "provenance": "manual_simulation",
            "generate_integrity_hash": True,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert ev_resp.status_code == 201, ev_resp.text
    ev = ev_resp.json()
    assert len(ev["integrity_hash"]) == 64
    assert "supersecretvalue" not in ev["description"]
    assert "[REDACTED]" in ev["description"]
    orig_hash = ev["integrity_hash"]
    assert orig_hash == compute_canonical_integrity_hash(
        evidence_reference=ev["evidence_reference"],
        evidence_type=EvidenceType.HEADER_SNAPSHOT,
        description=ev["description"],
        provenance=ev["provenance"],
    )
    evidence_audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "evidence.created",
            AuditLog.resource_id == ev["id"],
        )
    )
    assert evidence_audit is not None
    assert "description" not in evidence_audit.metadata_payload
    assert "evidence_reference" not in evidence_audit.metadata_payload

    fetched = pg_client.get(
        f"/api/v1/evidence/{ev['id']}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == ev["id"]

    bad_provenance = pg_client.post(
        f"/api/v1/findings/{fid}/evidence",
        json={
            "evidence_reference": "EV-REAL-001",
            "evidence_type": "schema_reference",
            "description": "Must reject provenance without a synthetic source.",
            "provenance": "production_capture",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert bad_provenance.status_code == 422

    # Duplicate evidence_reference on same finding -> 409
    assert (
        pg_client.post(
            f"/api/v1/findings/{fid}/evidence",
            json={
                "evidence_reference": "EV-LAB-001",
                "evidence_type": "configuration_note",
                "description": "Duplicate reference should conflict.",
                "provenance": "manual_simulation",
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # Update evidence recomputes integrity_hash
    ev_upd = pg_client.patch(
        f"/api/v1/evidence/{ev['id']}",
        json={"description": "Updated sanitized synthetic trace metadata."},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert ev_upd.status_code == 200
    assert ev_upd.json()["integrity_hash"] != orig_hash
    assert ev_upd.json()["integrity_hash"] == compute_canonical_integrity_hash(
        evidence_reference=ev_upd.json()["evidence_reference"],
        evidence_type=EvidenceType(ev_upd.json()["evidence_type"]),
        description=ev_upd.json()["description"],
        provenance=ev_upd.json()["provenance"],
    )

    # Detail endpoint includes evidence
    detail = pg_client.get(
        f"/api/v1/findings/{fid}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert detail.status_code == 200
    assert len(detail.json()["evidence_items"]) == 1

    # Risk summary & assessment summary reflect counts accurately
    summary = pg_client.get(
        f"/api/v1/risk-summary?assessment_id={assessment.id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert summary.status_code == 200
    sum_body = summary.json()
    assert sum_body["total_findings"] == 1
    assert sum_body["total_evidence"] == 1
    assert sum_body["by_severity"]["medium"] == 1
    assert sum_body["by_status"]["open"] == 1
    assert sum_body["by_priority"]["p2"] == 1
    target_summary = pg_client.get(
        f"/api/v1/risk-summary?target_id={assessment.target_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert target_summary.status_code == 200
    assert target_summary.json()["total_findings"] == 1

    assess_sum = pg_client.get(
        f"/api/v1/assessments/{assessment.id}/summary",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert assess_sum.status_code == 200
    assert assess_sum.json()["total_findings"] == 1
    assert assess_sum.json()["total_evidence"] == 1

    # Delete evidence
    assert (
        pg_client.delete(
            f"/api/v1/evidence/{ev['id']}",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 204
    )
    summary_after = pg_client.get(
        f"/api/v1/risk-summary?assessment_id={assessment.id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    ).json()
    assert summary_after["total_evidence"] == 0
