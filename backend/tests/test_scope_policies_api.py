"""API and RBAC tests for versioned ScopePolicy management."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.test_targets_api import _make_user_token


def _create_target(client: TestClient, token: str, name: str = "Scope-Test-Lab") -> str:
    resp = client.post(
        "/api/v1/targets",
        json={
            "name": name,
            "target_type": "api",
            "base_url": "http://mock-api:8080",
            "lab_reference": "docker-lab-api",
            "authorization_reference": "LAB-AUTH-100",
            "authorization_confirmed": True,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_scope_policy_versioning_admin_approval_and_revocation(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Analysts draft/revoke; only admins approve; activating v2 disables v1."""
    _, admin_token = _make_user_token(
        pg_session, email="sp-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        pg_session, email="sp-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        pg_session, email="sp-viewer@recontact.dev", role=UserRole.VIEWER
    )

    target_id = _create_target(pg_client, analyst_token)
    future_exp = (datetime.now(UTC) + timedelta(days=7)).isoformat()

    # Validation rejects past expiration or traversal path rules
    past_exp = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert (
        pg_client.post(
            f"/api/v1/targets/{target_id}/scope-policies",
            json={"allowed_lab_identifiers": ["mock-api:8080"], "expires_at": past_exp},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 422
    )
    assert (
        pg_client.post(
            f"/api/v1/targets/{target_id}/scope-policies",
            json={
                "allowed_lab_identifiers": ["mock-api:8080"],
                "allowed_hostnames": ["https://example.com"],
                "allowed_path_prefixes": ["/api/../secret"],
                "expires_at": future_exp,
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 422
    )

    # Analyst creates v1 draft
    v1 = pg_client.post(
        f"/api/v1/targets/{target_id}/scope-policies",
        json={
            "allowed_lab_identifiers": ["mock-api:8080"],
            "allowed_hostnames": ["Example.COM"],
            "allowed_path_prefixes": ["/api"],
            "excluded_paths": ["/api/admin"],
            "max_requests_per_sec": 3,
            "expires_at": future_exp,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert v1.status_code == 201
    v1_id = v1.json()["id"]
    assert v1.json()["version"] == 1
    assert v1.json()["authorization_status"] == "pending_review"
    assert v1.json()["policy_status"] == "draft"
    assert v1.json()["allowed_hostnames"] == ["example.com"]

    # Analyst can update draft before review
    v1_upd = pg_client.patch(
        f"/api/v1/scope-policies/{v1_id}",
        json={"max_requests_per_sec": 5, "allowed_hostnames": ["Api.Example.COM"]},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert v1_upd.status_code == 200
    assert v1_upd.json()["max_requests_per_sec"] == 5
    assert v1_upd.json()["allowed_hostnames"] == ["api.example.com"]

    # Analyst cannot approve (403); Viewer cannot create/revoke (403)
    assert (
        pg_client.post(
            f"/api/v1/scope-policies/{v1_id}/review",
            json={
                "decision": "approve",
                "activate": True,
                "review_note": "Approved after scope validation",
            },
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 403
    )
    assert (
        pg_client.post(
            f"/api/v1/scope-policies/{v1_id}/revoke",
            json={"reason": "Viewer unauthorized"},
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Admin approves & activates v1
    v1_approved = pg_client.post(
        f"/api/v1/scope-policies/{v1_id}/review",
        json={"decision": "approve", "activate": True, "review_note": "Verified lab scope"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert v1_approved.status_code == 200
    assert v1_approved.json()["authorization_status"] == "approved"
    assert v1_approved.json()["policy_status"] == "active"

    # Approved policy cannot be edited as draft (409)
    assert (
        pg_client.patch(
            f"/api/v1/scope-policies/{v1_id}",
            json={"max_requests_per_sec": 2},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # Create v2 draft and approve+activate -> disables v1 automatically
    v2 = pg_client.post(
        f"/api/v1/targets/{target_id}/scope-policies",
        json={
            "allowed_lab_identifiers": ["mock-api:8080"],
            "allowed_path_prefixes": ["/api/v2"],
            "expires_at": future_exp,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert v2.status_code == 201
    v2_id = v2.json()["id"]
    assert v2.json()["version"] == 2

    v2_approved = pg_client.post(
        f"/api/v1/scope-policies/{v2_id}/review",
        json={
            "decision": "approve",
            "activate": True,
            "review_note": "Approved for test activation",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert v2_approved.status_code == 200
    assert v2_approved.json()["policy_status"] == "active"

    v1_check = pg_client.get(
        f"/api/v1/scope-policies/{v1_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert v1_check.json()["policy_status"] == "disabled"

    # Admin cannot self-approve a draft they created (403 maker-checker)
    self_draft = pg_client.post(
        f"/api/v1/targets/{target_id}/scope-policies",
        json={
            "allowed_lab_identifiers": ["mock-api:8080"],
            "allowed_path_prefixes": ["/api/self"],
            "expires_at": future_exp,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert self_draft.status_code == 201
    assert (
        pg_client.post(
            f"/api/v1/scope-policies/{self_draft.json()['id']}/review",
            json={
                "decision": "approve",
                "activate": True,
                "review_note": "Attempt self-approval",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 403
    )

    # Analyst revokes v2 -> cannot be edited or re-reviewed
    v2_revoked = pg_client.post(
        f"/api/v1/scope-policies/{v2_id}/revoke",
        json={"reason": "Emergency scope halt"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert v2_revoked.status_code == 200
    assert v2_revoked.json()["authorization_status"] == "revoked"
    assert v2_revoked.json()["policy_status"] == "disabled"

    assert (
        pg_client.post(
            f"/api/v1/scope-policies/{v2_id}/review",
            json={
                "decision": "approve",
                "activate": True,
                "review_note": "Attempt stale policy review",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 409
    )
