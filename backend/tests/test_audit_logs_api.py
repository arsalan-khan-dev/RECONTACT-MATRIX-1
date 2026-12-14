"""API and RBAC tests for read-only /api/v1/audit-logs endpoint."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.test_targets_api import _make_user_token


def test_audit_logs_api_rbac_filtering_and_read_only(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Admin and analyst can query filtered audit logs; viewer is denied (403); no mutations."""
    _, admin_token = _make_user_token(
        pg_session, email="al-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        pg_session, email="al-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        pg_session, email="al-viewer@recontact.dev", role=UserRole.VIEWER
    )

    # Create a target to generate a target.created audit row
    pg_client.post(
        "/api/v1/targets",
        json={
            "name": "Audit-Query-Lab",
            "target_type": "web",
            "base_url": "http://juice-shop:3000",
            "lab_reference": "docker-lab",
            "authorization_reference": "AUTH-AL-1",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )

    # Viewer blocked (403)
    assert (
        pg_client.get(
            "/api/v1/audit-logs",
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Analyst & Admin allowed with filtering
    r_analyst = pg_client.get(
        "/api/v1/audit-logs?event_type=target.created&limit=10&offset=0",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert r_analyst.status_code == 200
    assert r_analyst.json()["total"] >= 1
    assert r_analyst.json()["items"][0]["event_type"] == "target.created"

    r_admin = pg_client.get(
        "/api/v1/audit-logs?outcome=denied",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_admin.status_code == 200
    assert any(
        item["event_type"] == "auth.workspace_access_denied"
        for item in r_admin.json()["items"]
    )

    # No POST/DELETE mutation routes exist on /audit-logs
    assert (
        pg_client.delete(
            "/api/v1/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 405
    )
