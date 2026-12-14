"""Security tests for encrypted target credential storage and access."""

import base64
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_current_user,
    get_db,
    get_settings,
    get_workspace_audit_service,
)
from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ServiceUnavailableError
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models import AuditLog, Target, TargetCredential, TargetStatus, User, UserRole
from app.models.workspace import Workspace, WorkspaceMembership, WorkspaceStatus
from app.schemas.target_credential import TargetCredentialWrite
from app.services.target_credential_vault import TargetCredentialVault
from tests.conftest import make_test_settings


class _MemorySession:
    def __init__(self, target: Target) -> None:
        self.target = target
        self.credential: TargetCredential | None = None

    def get(self, model: type, _key: UUID) -> object | None:
        if model is Target:
            return self.target
        if model is TargetCredential:
            return self.credential
        raise AssertionError(f"Unexpected model: {model}")

    def add(self, record: TargetCredential) -> None:
        self.credential = record

    def flush(self) -> None:
        if self.credential is not None:
            now = datetime.now(UTC)
            self.credential.created_at = self.credential.created_at or now
            self.credential.updated_at = self.credential.updated_at or now

    def delete(self, _record: TargetCredential) -> None:
        self.credential = None


class _AuditRecorder:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def record_event(self, **event: object) -> None:
        self.events.append(event)


def _make_user_token(db: Session, *, email: str, role: UserRole) -> tuple[User, str]:
    user = User(
        email=email,
        full_name=f"{role.value.title()} User",
        hashed_password=hash_password("StrongPass123"),
        role=role,
    )
    db.add(user)
    db.flush()
    token, _ = create_access_token(
        subject=user.id, role=user.role.value, settings=make_test_settings()
    )
    return user, token


def _create_workspace(pg_session: Session, admin: User, member: User) -> Workspace:
    workspace = Workspace(
        name="Credential Tests",
        slug=f"credential-tests-{uuid4().hex[:8]}",
        created_by=admin.id,
    )
    pg_session.add(workspace)
    pg_session.flush()
    pg_session.add_all(
        [
            WorkspaceMembership(
                workspace_id=workspace.id,
                user_id=admin.id,
                role=UserRole.ADMIN,
                is_active=True,
            ),
            WorkspaceMembership(
                workspace_id=workspace.id,
                user_id=member.id,
                role=member.role,
                is_active=True,
            ),
        ]
    )
    pg_session.flush()
    return workspace


def _create_target(client: TestClient, token: str, workspace_id: UUID) -> UUID:
    response = client.post(
        "/api/v1/targets",
        json={
            "name": "Credential-Vault-Lab",
            "target_type": "api",
            "base_url": "https://vault-lab.example.test",
            "lab_reference": "isolated-vault-lab",
            "authorization_reference": "AUTH-VLT-01",
        },
        headers={
            "Authorization": f"Bearer {token}",
            "X-Workspace-ID": str(workspace_id),
        },
    )
    assert response.status_code == 201
    return UUID(response.json()["id"])


def test_target_credentials_are_encrypted_write_only_and_audited(
    pg_client: TestClient, pg_session: Session
) -> None:
    admin, admin_token = _make_user_token(
        pg_session, email="vault-admin@recontact.dev", role=UserRole.ADMIN
    )
    analyst, analyst_token = _make_user_token(
        pg_session, email="vault-analyst@recontact.dev", role=UserRole.ANALYST
    )
    workspace = _create_workspace(pg_session, admin, analyst)
    target_id = _create_target(pg_client, analyst_token, workspace.id)
    path = f"/api/v1/targets/{target_id}/credentials"
    secret_value = "vault-canary-not-for-export-123"
    headers = {
        "Authorization": f"Bearer {admin_token}",
        "X-Workspace-ID": str(workspace.id),
    }

    written = pg_client.put(
        path,
        json={"auth_type": "bearer", "secret": secret_value},
        headers=headers,
    )
    assert written.status_code == 200
    assert written.json()["configured"] is True
    assert secret_value not in written.text

    stored = pg_session.get(TargetCredential, target_id)
    assert stored is not None
    assert secret_value.encode() not in stored.ciphertext
    assert len(stored.nonce) == 12

    status = pg_client.get(path, headers=headers)
    assert status.status_code == 200
    assert status.json()["auth_type"] == "bearer"
    assert secret_value not in status.text

    material = TargetCredentialVault(
        pg_session,
        settings=make_test_settings(),
        workspace_id=workspace.id,
    ).get_auth_material(target_id, actor=admin)
    assert material.secret.get_secret_value() == secret_value
    assert secret_value not in repr(material)

    audit_rows = pg_session.scalars(
        select(AuditLog).where(AuditLog.resource_id == str(target_id))
    ).all()
    assert {row.event_type for row in audit_rows} >= {
        "target.credentials.created",
        "target.credentials.used",
    }
    assert all(secret_value not in str(row.metadata_payload) for row in audit_rows)

    denied_write = pg_client.put(
        path,
        json={"auth_type": "bearer", "secret": secret_value},
        headers={
            "Authorization": f"Bearer {analyst_token}",
            "X-Workspace-ID": str(workspace.id),
        },
    )
    denied_read = pg_client.get(
        path,
        headers={
            "Authorization": f"Bearer {analyst_token}",
            "X-Workspace-ID": str(workspace.id),
        },
    )
    assert denied_write.status_code == denied_read.status_code == 403
    assert secret_value not in denied_write.text + denied_read.text
    denied_events = pg_session.scalars(
        select(AuditLog).where(
            AuditLog.event_type == "auth.workspace_access_denied",
            AuditLog.actor_id == analyst.id,
        )
    ).all()
    assert len(denied_events) >= 2
    assert all(secret_value not in str(row.metadata_payload) for row in denied_events)

    deleted = pg_client.delete(path, headers=headers)
    assert deleted.status_code == 204
    assert pg_session.get(TargetCredential, target_id) is None


def test_invalid_credential_payload_never_echoes_submitted_secret(
    pg_client: TestClient, pg_session: Session
) -> None:
    admin, admin_token = _make_user_token(
        pg_session, email="vault-invalid-admin@recontact.dev", role=UserRole.ADMIN
    )
    analyst, analyst_token = _make_user_token(
        pg_session, email="vault-invalid-analyst@recontact.dev", role=UserRole.ANALYST
    )
    workspace = _create_workspace(pg_session, admin, analyst)
    target_id = _create_target(pg_client, analyst_token, workspace.id)
    secret_value = "validation-error-must-not-leak"
    response = pg_client.put(
        f"/api/v1/targets/{target_id}/credentials",
        json={"auth_type": "basic", "secret": secret_value},
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-Workspace-ID": str(workspace.id),
        },
    )
    assert response.status_code == 422
    assert secret_value not in response.text


def test_missing_or_wrong_encryption_key_fails_closed_and_audits(
    pg_client: TestClient, pg_session: Session
) -> None:
    admin, admin_token = _make_user_token(
        pg_session, email="vault-config-admin@recontact.dev", role=UserRole.ADMIN
    )
    analyst, analyst_token = _make_user_token(
        pg_session, email="vault-config-analyst@recontact.dev", role=UserRole.ANALYST
    )
    workspace = _create_workspace(pg_session, admin, analyst)
    target_id = _create_target(pg_client, analyst_token, workspace.id)
    payload = TargetCredentialWrite(auth_type="bearer", secret="test-key-failure")
    keyless_settings = make_test_settings(TARGET_CREDENTIALS_ENCRYPTION_KEY=None)
    pg_client.app.dependency_overrides[get_settings] = lambda: keyless_settings
    response = pg_client.put(
        f"/api/v1/targets/{target_id}/credentials",
        json={"auth_type": "bearer", "secret": "http-key-failure"},
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-Workspace-ID": str(workspace.id),
        },
    )
    assert response.status_code == 503
    assert "http-key-failure" not in response.text

    vault_without_key = TargetCredentialVault(
        pg_session, settings=keyless_settings, workspace_id=workspace.id
    )

    with pytest.raises(ServiceUnavailableError):
        vault_without_key.set_credentials(target_id, payload, actor=admin)
    assert pg_session.get(TargetCredential, target_id) is None

    valid_settings = make_test_settings()
    TargetCredentialVault(
        pg_session,
        settings=valid_settings,
        workspace_id=workspace.id,
    ).set_credentials(target_id, payload, actor=admin)
    wrong_key = base64.urlsafe_b64encode(b"x" * 32).decode()
    vault_with_wrong_key = TargetCredentialVault(
        pg_session,
        settings=make_test_settings(TARGET_CREDENTIALS_ENCRYPTION_KEY=wrong_key),
        workspace_id=workspace.id,
    )
    with pytest.raises(ServiceUnavailableError):
        vault_with_wrong_key.get_auth_material(target_id, actor=admin)

    failure_events = pg_session.scalars(
        select(AuditLog).where(
            AuditLog.event_type == "target.credentials.failure",
            AuditLog.resource_id == str(target_id),
        )
    ).all()
    assert {row.metadata_payload["reason"] for row in failure_events} >= {
        "encryption_key_unavailable",
        "decryption_failed",
    }
    assert all("test-key-failure" not in str(row.metadata_payload) for row in failure_events)


def test_encryption_key_configuration_is_strict() -> None:
    base = {
        "JWT_SECRET_KEY": "test-only-signing-key-that-is-over-32-characters-long",
        "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/recontact",
    }
    invalid_key = "invalid-key-must-not-be-in-validation-logs"
    with pytest.raises(ValidationError, match="32 random bytes") as validation_error:
        Settings(
            _env_file=None,
            **base,
            TARGET_CREDENTIALS_ENCRYPTION_KEY=invalid_key,
        )
    assert invalid_key not in str(validation_error.value)

    with pytest.raises(ValidationError, match="must be configured in production"):
        Settings(
            _env_file=None,
            **base,
            APP_ENV="production",
            CORS_ORIGINS=["https://console.example"],
            REPORT_STORAGE_DIR="/app/reports",
        )


def test_vault_encrypts_and_decrypts_only_for_admin_with_audit() -> None:
    target_id = uuid4()
    workspace_id = uuid4()
    target = Target(id=target_id, workspace_id=workspace_id, status=TargetStatus.DRAFT)
    admin = User(
        id=uuid4(),
        email="vault-unit-admin@recontact.dev",
        full_name="Vault Admin",
        hashed_password="not-a-real-password",
        role=UserRole.ADMIN,
    )
    analyst = User(
        id=uuid4(),
        email="vault-unit-analyst@recontact.dev",
        full_name="Vault Analyst",
        hashed_password="not-a-real-password",
        role=UserRole.ANALYST,
    )
    db = _MemorySession(target)
    audit = _AuditRecorder()
    vault = TargetCredentialVault(
        db,
        audit_service=audit,
        settings=make_test_settings(),
        workspace_id=workspace_id,
    )  # type: ignore[arg-type]
    secret_value = "in-process-vault-only-secret"
    payload = TargetCredentialWrite(
        auth_type="api_key",
        header_name="X-Lab-Key",
        secret=secret_value,
    )

    status = vault.set_credentials(target_id, payload, actor=admin)
    assert status.configured is True
    assert status.auth_type == "api_key"
    assert db.credential is not None
    assert secret_value.encode() not in db.credential.ciphertext

    wrong_key = base64.urlsafe_b64encode(b"wrong-key-material-32-bytes!!!!!").decode()
    wrong_key_vault = TargetCredentialVault(
        db,
        audit_service=audit,  # type: ignore[arg-type]
        settings=make_test_settings(TARGET_CREDENTIALS_ENCRYPTION_KEY=wrong_key),
        workspace_id=workspace_id,
    )
    with pytest.raises(ServiceUnavailableError):
        wrong_key_vault.get_auth_material(target_id, actor=admin)

    with pytest.raises(AuthorizationError):
        vault.get_auth_material(target_id, actor=analyst)
    assert len(audit.events) == 2

    material = vault.get_auth_material(target_id, actor=admin)
    assert material.target_id == target_id
    assert material.header_name == "X-Lab-Key"
    assert material.secret.get_secret_value() == secret_value
    assert secret_value not in repr(material)
    assert {event["event_type"] for event in audit.events} == {
        "target.credentials.created",
        "target.credentials.failure",
        "target.credentials.used",
    }
    assert all(secret_value not in str(event["metadata"]) for event in audit.events)


def test_vault_key_failure_does_not_store_or_return_plaintext() -> None:
    target_id = uuid4()
    workspace_id = uuid4()
    target = Target(id=target_id, workspace_id=workspace_id, status=TargetStatus.DRAFT)
    admin = User(
        id=uuid4(),
        email="vault-unit-key-admin@recontact.dev",
        full_name="Vault Admin",
        hashed_password="not-a-real-password",
        role=UserRole.ADMIN,
    )
    db = _MemorySession(target)
    audit = _AuditRecorder()
    vault = TargetCredentialVault(
        db,
        audit_service=audit,  # type: ignore[arg-type]
        settings=make_test_settings(TARGET_CREDENTIALS_ENCRYPTION_KEY=None),
        workspace_id=workspace_id,
    )
    secret_value = "never-return-this-key"

    with pytest.raises(ServiceUnavailableError):
        vault.set_credentials(
            target_id,
            TargetCredentialWrite(auth_type="bearer", secret=secret_value),
            actor=admin,
        )
    assert db.credential is None
    assert audit.events[0]["metadata"] == {"reason": "encryption_key_unavailable"}
    assert secret_value not in str(audit.events[0])


def test_non_admin_credential_api_access_is_denied_and_audited() -> None:
    analyst = User(
        id=uuid4(),
        email="vault-route-analyst@recontact.dev",
        full_name="Vault Analyst",
        hashed_password="not-a-real-password",
        role=UserRole.ANALYST,
    )
    audit = _AuditRecorder()
    app = create_app(settings_override=make_test_settings())
    app.dependency_overrides[get_current_user] = lambda: analyst
    app.dependency_overrides[get_workspace_audit_service] = lambda: audit  # type: ignore[assignment]
    app.dependency_overrides[get_db] = lambda: object()  # type: ignore[assignment]
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    workspace_id = uuid4()
    workspace = Workspace(
        id=workspace_id,
        name="Test Workspace",
        slug="test-workspace",
        status=WorkspaceStatus.ACTIVE,
        created_by=uuid4(),
    )
    app.dependency_overrides[get_active_workspace] = lambda: ActiveWorkspaceContext(
        workspace=workspace,
        membership_role=UserRole.ANALYST,
    )
    target_id = uuid4()
    secret_value = "non-admin-must-not-export-this"

    with TestClient(app) as client:
        response = client.put(
            f"/api/v1/targets/{target_id}/credentials",
            json={"auth_type": "bearer", "secret": secret_value},
            headers={"X-Workspace-ID": str(workspace_id)},
        )

    assert response.status_code == 403
    assert secret_value not in response.text
    assert audit.events[0]["event_type"] == "auth.workspace_access_denied"
    assert secret_value not in str(audit.events[0])
