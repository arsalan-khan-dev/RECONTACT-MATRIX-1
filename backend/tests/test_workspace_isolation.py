"""Mocked workspace-context and stale-session isolation tests."""

from uuid import uuid4

import pytest

from app.api.deps import ActiveWorkspaceContext, get_active_workspace
from app.core.exceptions import AuthorizationError
from app.models.user import UserRole
from app.models.workspace import (
    Workspace,
    WorkspaceMembership,
    WorkspaceMembershipStatus,
    WorkspaceStatus,
)


class _FakeRequest:
    pass


class _FakeDb:
    def __init__(self, workspace: Workspace | None) -> None:
        self.workspace = workspace

    def get(self, _model: object, _workspace_id: object) -> Workspace | None:
        return self.workspace


def test_missing_workspace_context_is_rejected() -> None:
    user_id = uuid4()
    user = type("User", (), {"id": user_id})()

    with pytest.raises(AuthorizationError):
        get_active_workspace(
            request=_FakeRequest(),
            current_user=user,
            db=_FakeDb(None),
            x_workspace_id=None,
        )


def test_invalid_workspace_identifier_is_rejected() -> None:
    user = type("User", (), {"id": uuid4})()

    with pytest.raises(AuthorizationError):
        get_active_workspace(
            request=_FakeRequest(),
            current_user=user,
            db=_FakeDb(None),
            x_workspace_id="not-a-uuid",
        )


def test_removed_workspace_membership_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    workspace_id = uuid4()
    workspace = Workspace(
        id=workspace_id,
        name="Workspace A",
        slug="workspace-a",
        status=WorkspaceStatus.ACTIVE,
        created_by=uuid4(),
    )
    user = type("User", (), {"id": uuid4})()

    monkeypatch.setattr(
        "app.repositories.workspace_repository.WorkspaceRepository.get_membership",
        lambda _self, **_kwargs: None,
    )

    with pytest.raises(AuthorizationError):
        get_active_workspace(
            request=_FakeRequest(),
            current_user=user,
            db=_FakeDb(workspace),
            x_workspace_id=str(workspace_id),
        )


def test_active_workspace_membership_preserves_workspace_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = uuid4()
    workspace = Workspace(
        id=workspace_id,
        name="Workspace A",
        slug="workspace-a",
        status=WorkspaceStatus.ACTIVE,
        created_by=uuid4(),
    )
    user_id = uuid4()
    user = type("User", (), {"id": user_id})()
    membership = WorkspaceMembership(
        workspace_id=workspace_id,
        user_id=user_id,
        role=UserRole.ANALYST,
        status=WorkspaceMembershipStatus.ACTIVE,
        is_active=True,
    )

    monkeypatch.setattr(
        "app.repositories.workspace_repository.WorkspaceRepository.get_membership",
        lambda _self, **_kwargs: membership,
    )

    context = get_active_workspace(
        request=_FakeRequest(),
        current_user=user,
        db=_FakeDb(workspace),
        x_workspace_id=str(workspace_id),
    )

    assert isinstance(context, ActiveWorkspaceContext)
    assert context.workspace_id == workspace_id
    assert context.membership_role == UserRole.ANALYST


class _WorkspaceRejectingDb:
    def scalar(self, _statement: object) -> None:
        return None


def test_cross_workspace_target_read_returns_not_found() -> None:
    from app.repositories.target_repository import TargetRepository

    repo = TargetRepository(_WorkspaceRejectingDb())  # type: ignore[arg-type]
    assert repo.get_by_id(uuid4(), workspace_id=uuid4()) is None


def test_cross_workspace_target_mutation_returns_not_found() -> None:
    from app.core.exceptions import NotFoundError
    from app.schemas.target import TargetUpdate
    from app.services.target_service import TargetService

    service = TargetService(_WorkspaceRejectingDb(), workspace_id=uuid4())  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        service.update_target(uuid4(), TargetUpdate(name="attempted mutation"), actor=object())


def test_target_routes_hide_and_reject_cross_workspace_mutation() -> None:
    from fastapi.testclient import TestClient

    from app.api.deps import (
        ActiveWorkspaceContext,
        get_active_workspace,
        get_current_user,
        get_db,
        get_workspace_audit_service,
    )
    from app.main import create_app
    from app.models.user import User
    from app.models.workspace import Workspace
    from tests.conftest import make_test_settings

    workspace_id = uuid4()
    user = User(
        id=uuid4(),
        email="workspace-route-analyst@example.test",
        full_name="Workspace Route Analyst",
        hashed_password="not-used",
        role=UserRole.ANALYST,
        is_active=True,
    )
    workspace = Workspace(
        id=workspace_id,
        name="Workspace A",
        slug="workspace-route-a",
        created_by=uuid4(),
    )
    audit = type("Audit", (), {"record_event": lambda *_args, **_kwargs: None})()
    app = create_app(settings_override=make_test_settings())
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_active_workspace] = lambda: ActiveWorkspaceContext(
        workspace=workspace,
        membership_role=UserRole.ANALYST,
    )
    app.dependency_overrides[get_db] = lambda: _WorkspaceRejectingDb()
    app.dependency_overrides[get_workspace_audit_service] = lambda: audit

    with TestClient(app) as client:
        headers = {"X-Workspace-ID": str(workspace_id)}
        target_id = uuid4()
        read_response = client.get(f"/api/v1/targets/{target_id}", headers=headers)
        mutation_response = client.patch(
            f"/api/v1/targets/{target_id}",
            headers=headers,
            json={"name": "attempted cross-tenant rename"},
        )

    assert read_response.status_code == 404
    assert mutation_response.status_code == 404


def test_cross_workspace_assessment_read_returns_not_found() -> None:
    from app.repositories.assessment_repository import AssessmentRepository

    repo = AssessmentRepository(_WorkspaceRejectingDb())  # type: ignore[arg-type]
    assert repo.get_by_id(uuid4(), workspace_id=uuid4()) is None


def test_cross_workspace_finding_read_returns_not_found() -> None:
    from app.repositories.finding_repository import FindingRepository

    repo = FindingRepository(_WorkspaceRejectingDb())  # type: ignore[arg-type]
    assert repo.get_by_id(uuid4(), workspace_id=uuid4()) is None


class _NoQueryDb:
    def scalar(self, _statement: object) -> None:
        raise AssertionError("A tenant repository must not query without workspace context.")


def test_tenant_repositories_fail_closed_without_workspace_context() -> None:
    from app.repositories.assessment_repository import AssessmentRepository
    from app.repositories.assessment_run_repository import AssessmentRunRepository
    from app.repositories.asset_repository import AssetRepository
    from app.repositories.finding_repository import FindingRepository
    from app.repositories.scope_policy_repository import ScopePolicyRepository
    from app.repositories.target_repository import TargetRepository

    db = _NoQueryDb()
    assert TargetRepository(db).get_by_id(uuid4()) is None  # type: ignore[arg-type]
    assert TargetRepository(db).list_targets()[0] == []  # type: ignore[arg-type]
    assert AssessmentRepository(db).get_by_id(uuid4()) is None  # type: ignore[arg-type]
    assert AssessmentRepository(db).list_assessments()[0] == []  # type: ignore[arg-type]
    assert AssessmentRunRepository(db).get_by_id_for_update(uuid4()) is None  # type: ignore[arg-type]
    assert AssessmentRunRepository(db).list_runs()[0] == []  # type: ignore[arg-type]
    assert FindingRepository(db).get_by_id(uuid4()) is None  # type: ignore[arg-type]
    assert FindingRepository(db).list_findings()[0] == []  # type: ignore[arg-type]
    assert ScopePolicyRepository(db).get_by_id_for_update(uuid4()) is None  # type: ignore[arg-type]
    assert AssetRepository(db).get_by_id(uuid4()) is None  # type: ignore[arg-type]


def test_membership_revocation_bumps_auth_version_and_rejects_existing_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import ISOLATED_TEST_DATABASE_NAME, Settings
    from app.core.exceptions import AuthenticationError
    from app.models.user import User
    from app.repositories.workspace_repository import WorkspaceRepository
    from app.services.auth_service import AuthService

    user = User(
        id=uuid4(),
        email="revoked@example.test",
        full_name="Revoked Member",
        hashed_password="not-used",
        role=UserRole.ANALYST,
        is_active=True,
        auth_version=4,
    )
    membership = type(
        "Membership",
        (),
        {
            "user_id": uuid4(),
            "status": WorkspaceMembershipStatus.ACTIVE,
            "is_active": True,
            "removed_at": None,
            "removed_by": None,
        },
    )()
    membership.user_id = user.id

    class _Db:
        def get(self, _model: object, _user_id: object) -> User:
            return user

        def flush(self) -> None:
            pass

    WorkspaceRepository(_Db()).remove_membership(  # type: ignore[arg-type]
        membership=membership,
        removed_by=uuid4(),
    )
    assert user.auth_version == 5
    assert membership.status == WorkspaceMembershipStatus.REMOVED
    assert membership.is_active is False

    monkeypatch.setattr(
        "app.services.auth_service.decode_access_token",
        lambda *_args: {"sub": str(user.id), "auth_version": 4},
    )
    service = AuthService(
        db=object(),  # type: ignore[arg-type]
        settings=Settings(
            _env_file=None,
            APP_ENV="test",
            JWT_SECRET_KEY="test-only-signing-key-that-is-over-32-characters-long",
            JWT_ALGORITHM="HS256",
            DATABASE_URL=(
                f"postgresql+psycopg://test:test@localhost/{ISOLATED_TEST_DATABASE_NAME}"
            ),
            TEST_DATABASE_NAME=ISOLATED_TEST_DATABASE_NAME,
        ),
        audit_service=type("Audit", (), {"record_event": lambda *_args, **_kwargs: None})(),
    )
    service.users.get_by_id = lambda _user_id: user  # type: ignore[method-assign]
    with pytest.raises(AuthenticationError, match="session is no longer valid"):
        service.resolve_user_from_token("already-issued-token")


def test_membership_revocation_invalidates_session_and_blocks_cross_workspace_mutation(
    pg_client, pg_session
) -> None:
    from app.core.security import hash_password
    from app.models.target import Target, TargetStatus, TargetType
    from app.models.user import User
    from app.models.workspace import Workspace, WorkspaceMembership

    password = "workspace-test-password"
    admin = User(
        email="workspace-admin@recontact.dev",
        full_name="Workspace Admin",
        hashed_password=hash_password(password),
        role=UserRole.ADMIN,
        is_active=True,
    )
    member = User(
        email="workspace-member@recontact.dev",
        full_name="Workspace Member",
        hashed_password=hash_password(password),
        role=UserRole.ANALYST,
        is_active=True,
    )
    pg_session.add_all([admin, member])
    pg_session.flush()

    workspace_a = Workspace(
        name="Workspace A",
        slug=f"workspace-a-{uuid4().hex[:8]}",
        created_by=admin.id,
    )
    workspace_b = Workspace(
        name="Workspace B",
        slug=f"workspace-b-{uuid4().hex[:8]}",
        created_by=admin.id,
    )
    pg_session.add_all([workspace_a, workspace_b])
    pg_session.flush()
    pg_session.add_all(
        [
            WorkspaceMembership(
                workspace_id=workspace_a.id,
                user_id=admin.id,
                role=UserRole.ADMIN,
                is_active=True,
            ),
            WorkspaceMembership(
                workspace_id=workspace_a.id,
                user_id=member.id,
                role=UserRole.ANALYST,
                is_active=True,
            ),
        ]
    )
    target_b = Target(
        workspace_id=workspace_b.id,
        name="Private target B",
        target_type=TargetType.WEB,
        base_url="https://private-b.example.test",
        lab_reference="private-lab-b",
        authorization_reference="test-only",
        authorization_confirmed=False,
        status=TargetStatus.DRAFT,
        created_by=admin.id,
    )
    pg_session.add(target_b)
    pg_session.flush()

    admin_token = pg_client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": password},
    ).json()["access_token"]
    member_token = pg_client.post(
        "/api/v1/auth/login",
        json={"email": member.email, "password": password},
    ).json()["access_token"]
    member_headers = {
        "Authorization": f"Bearer {member_token}",
        "X-Workspace-ID": str(workspace_a.id),
    }

    read_response = pg_client.get(f"/api/v1/targets/{target_b.id}", headers=member_headers)
    mutation_response = pg_client.patch(
        f"/api/v1/targets/{target_b.id}",
        headers=member_headers,
        json={"name": "Mutated from workspace A"},
    )
    assert read_response.status_code == 404
    assert mutation_response.status_code == 404
    assert pg_session.get(Target, target_b.id).name == "Private target B"

    revoke_response = pg_client.delete(
        f"/api/v1/workspaces/{workspace_a.id}/memberships/{member.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert revoke_response.status_code == 204
    stale_session_response = pg_client.get("/api/v1/targets", headers=member_headers)
    assert stale_session_response.status_code == 401
