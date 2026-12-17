"""Business logic for the Milestone B1 assessment run governance foundation."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.correlation import get_correlation_id
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.core.hostnames import normalize_exact_hostname
from app.core.sanitization import sanitize_mapping, sanitize_string
from app.models.assessment import Assessment, AssessmentStatus
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApprovalDecision,
    RunEvent,
)
from app.models.audit_log import AuditOutcome
from app.models.scope_policy import (
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)
from app.models.security_intelligence import (
    AssessmentAuthorization,
    AuthorizationStatus,
    OwnershipVerificationStatus,
)
from app.models.target import Target, TargetStatus
from app.models.user import User, UserRole
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.assessment_run_repository import AssessmentRunRepository
from app.repositories.scope_policy_repository import ScopePolicyRepository
from app.repositories.target_repository import TargetRepository
from app.schemas.assessment_run import (
    AssessmentRunCancellationRequest,
    AssessmentRunPauseResumeRequest,
    AssessmentRunCreate,
    AssessmentRunDetailRead,
    AssessmentRunRead,
    AssessmentRunStaleRecoveryRequest,
    AssessmentRunSubmit,
    PaginatedAssessmentRunsResponse,
    PaginatedRunEventsResponse,
    RunApprovalRead,
    RunApprovalRequest,
    RunEventRead,
)
from app.services.assessment_adapters import (
    AUTHORIZED_ADAPTER_ID,
    LOCAL_ADAPTER_ID,
    LOCAL_FIXTURE_ID,
    LOCAL_FIXTURE_PATHS,
    LOCAL_FIXTURE_SCOPE_IDENTIFIER,
)
from app.services.audit_service import AuditService
from app.services.authorized_config_contract import AUTHORIZED_CONFIG_ADAPTER_ID
from app.services.authorized_live_contract import (
    AUTHORIZED_LIVE_ADAPTER_ID,
    AUTHORIZED_LIVE_MODE,
)
from app.services.universal_assessment_modules import UNIVERSAL_MODULES

STALE_RUN_RECOVERY_GRACE = timedelta(seconds=60)
STALE_RUN_RECOVERY_FAILURE_CODE = "worker_lost_after_deadline"


class AssessmentRunService:
    """Create and govern pinned run plans with mode-specific authorization checks."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.runs = AssessmentRunRepository(db)
        self.assessments = AssessmentRepository(db)
        self.targets = TargetRepository(db)
        self.policies = ScopePolicyRepository(db)
        self.audit = audit_service or AuditService(db)

    @staticmethod
    def _canonical_plan_hash(
        *,
        assessment_id,
        target_id,
        scope_policy_id,
        scope_policy_version,
        authorization_id,
        target_hostname,
        execution_mode,
        adapter_id,
        local_fixture_id,
        profile_id,
        profile_version,
        synthetic_fixture_id,
        selected_modules: list[str] | None = None,
    ) -> str:
        payload = {
            "assessment_id": str(assessment_id),
            "target_id": str(target_id),
            "scope_policy_id": str(scope_policy_id),
            "scope_policy_version": scope_policy_version,
            "authorization_id": str(authorization_id) if authorization_id else None,
            "target_hostname": target_hostname,
            "execution_mode": execution_mode,
            "adapter_id": adapter_id,
            "local_fixture_id": local_fixture_id,
            "profile_id": profile_id,
            "profile_version": profile_version,
            "synthetic_fixture_id": synthetic_fixture_id,
        }
        if selected_modules is not None:
            payload["selected_modules"] = selected_modules
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return sha256(canonical.encode("utf-8")).hexdigest()

    def _resolve_authorization(
        self,
        assessment: Assessment,
        *,
        target_hostname: str | None = None,
        required_evidence_type: str | None = None,
    ) -> AssessmentAuthorization | None:
        statement = (
            select(AssessmentAuthorization)
            .where(AssessmentAuthorization.assessment_id == assessment.id)
            .order_by(
                AssessmentAuthorization.valid_until.desc(),
                AssessmentAuthorization.created_at.desc(),
            )
        )
        if target_hostname is not None:
            statement = statement.with_for_update()
        authorizations = list(self.db.scalars(statement).all())
        if not authorizations:
            return None

        now = datetime.now(UTC)
        matching: list[AssessmentAuthorization] = []
        for authorization in authorizations:
            if authorization.status != AuthorizationStatus.APPROVED:
                continue
            valid_from = authorization.valid_from.astimezone(UTC)
            valid_until = authorization.valid_until.astimezone(UTC)
            if not valid_from <= now < valid_until:
                continue
            if target_hostname is None and required_evidence_type is None:
                return authorization
            if target_hostname is None:
                evidence_metadata = authorization.evidence_metadata or {}
                if (
                    authorization.ownership_verification_status
                    == OwnershipVerificationStatus.VERIFIED
                    and authorization.authorized_hostnames
                    == [LOCAL_FIXTURE_SCOPE_IDENTIFIER.split(":", 1)[0]]
                    and authorization.evidence_reference
                    and evidence_metadata.get("type") == required_evidence_type
                ):
                    matching.append(authorization)
                continue
            hostnames = authorization.authorized_hostnames or []
            if (
                authorization.ownership_verification_status == "verified"
                and target_hostname in hostnames
                and authorization.evidence_reference
                and authorization.evidence_metadata
            ):
                matching.append(authorization)

        if (
            target_hostname is not None or required_evidence_type is not None
        ) and len(matching) == 1:
            return matching[0]

        raise ConflictError(
            (
                "The assessment has no unique, verified, currently valid authorization "
                "for the exact target hostname."
                if target_hostname is not None
                else "The assessment has no currently approved authorization."
            ),
            code="scope_authorization_denied",
        )

    def _revalidate_scope(
        self,
        assessment: Assessment,
        policy: ScopePolicy,
        *,
        target_hostname: str | None = None,
        required_evidence_type: str | None = None,
        allow_http_target: bool = False,
    ) -> tuple[Target, ScopePolicy, AssessmentAuthorization | None]:
        target = self.targets.get_by_id_for_update(
            assessment.target_id, workspace_id=assessment.workspace_id
        )
        if target is None:
            raise ConflictError(
                "Pinned target no longer exists.",
                code="scope_authorization_denied",
            )
        if target.status != TargetStatus.ACTIVE:
            raise ConflictError(
                f"Pinned target is not active (status={target.status.value}).",
                code="scope_authorization_denied",
            )
        if not target.authorization_confirmed:
            raise ConflictError(
                "Pinned target authorization is not confirmed.",
                code="scope_authorization_denied",
            )
        if policy.target_id != target.id:
            raise ConflictError(
                "Pinned scope policy does not belong to the assessment target.",
                code="scope_authorization_denied",
            )
        if policy.authorization_status != ScopeAuthorizationStatus.APPROVED:
            raise ConflictError(
                "Pinned scope policy is not approved.",
                code="scope_authorization_denied",
            )
        if policy.policy_status != ScopePolicyStatus.ACTIVE:
            raise ConflictError(
                "Pinned scope policy is not active.",
                code="scope_authorization_denied",
            )
        if policy.expires_at.astimezone(UTC) <= datetime.now(UTC):
            raise ConflictError(
                "Pinned scope policy has expired.",
                code="scope_authorization_denied",
            )
        if target_hostname is not None:
            try:
                current_hostname = (
                    self._live_target_hostname(target.base_url)
                    if allow_http_target
                    else self._https_homepage_hostname(target.base_url)
                )
            except ValueError as exc:
                raise ConflictError(
                    (
                        "Authorized live runs require a valid HTTP/HTTPS target URL."
                        if allow_http_target
                        else "Authorized configuration runs require a fixed HTTPS homepage."
                    ),
                    code="scope_authorization_denied",
                ) from exc
            if current_hostname != target_hostname:
                raise ConflictError(
                    "Target hostname changed after the authorized run was pinned.",
                    code="scope_authorization_denied",
                )
        authorization = self._resolve_authorization(
            assessment,
            target_hostname=target_hostname,
            required_evidence_type=required_evidence_type,
        )
        return target, policy, authorization

    @staticmethod
    def _https_homepage_hostname(base_url: str) -> str:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme.casefold() != "https"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.port not in (None, 443)
            or parsed.hostname is None
        ):
            raise ValueError("Target must identify only an HTTPS homepage on port 443.")
        return normalize_exact_hostname(parsed.hostname)

    @staticmethod
    def _live_target_hostname(base_url: str) -> str:
        parsed = urlsplit(base_url.strip())
        if (
            parsed.scheme.casefold() not in ("http", "https")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.hostname is None
        ):
            raise ValueError("Target must identify a valid http:// or https:// URL.")
        return normalize_exact_hostname(parsed.hostname)

    @staticmethod
    def _validate_execution_mode_context(
        *,
        execution_mode: str,
        adapter_id: str,
        local_fixture_id: str | None,
        target_hostname: str | None,
        policy: ScopePolicy,
        authorization: AssessmentAuthorization | None,
    ) -> None:
        if execution_mode == "synthetic":
            return
        if authorization is None or not authorization.evidence_reference:
            raise ConflictError(
                "Non-synthetic runs require approved authorization with an evidence reference.",
                code="scope_authorization_denied",
            )
        if execution_mode == "controlled_local":
            if adapter_id != LOCAL_ADAPTER_ID or local_fixture_id != LOCAL_FIXTURE_ID:
                raise ConflictError(
                    "The controlled-local adapter or fixture is not allowlisted.",
                    code="invalid_run_profile",
                )
            if (
                authorization is None
                or authorization.ownership_verification_status
                != OwnershipVerificationStatus.VERIFIED
                or authorization.authorized_hostnames
                != [LOCAL_FIXTURE_SCOPE_IDENTIFIER.split(":", 1)[0]]
                or (authorization.evidence_metadata or {}).get("type")
                != "local_fixture_consent"
            ):
                raise ConflictError(
                    "Controlled-local runs require independently approved consent for "
                    "the fixed built-in fixture.",
                    code="scope_authorization_denied",
                )
            if LOCAL_FIXTURE_SCOPE_IDENTIFIER not in policy.allowed_lab_identifiers:
                raise ConflictError(
                    "The approved scope must allowlist the fixed controlled fixture service.",
                    code="scope_authorization_denied",
                )
            for path in LOCAL_FIXTURE_PATHS:
                if not any(
                    path == prefix.rstrip("/")
                    or path.startswith(prefix.rstrip("/") + "/")
                    or prefix == "/"
                    for prefix in policy.allowed_path_prefixes
                ):
                    raise ConflictError(
                        "The approved scope does not include every controlled fixture path.",
                        code="scope_authorization_denied",
                    )
                if any(
                    path == excluded.rstrip("/") or path.startswith(excluded.rstrip("/") + "/")
                    for excluded in policy.excluded_paths
                ):
                    raise ConflictError(
                        "The approved scope excludes a controlled fixture path.",
                        code="scope_authorization_denied",
                    )
            return
        if execution_mode == "authorized_config":
            if adapter_id != AUTHORIZED_CONFIG_ADAPTER_ID or local_fixture_id is not None:
                raise ConflictError(
                    "The authorized configuration adapter is not allowlisted.",
                    code="adapter_unavailable",
                )
            if not target_hostname:
                raise ConflictError(
                    "The authorized target hostname is missing.",
                    code="scope_authorization_denied",
                )
            if authorization is None or authorization.ownership_verification_status != "verified":
                raise ConflictError(
                    "A reviewer-verified domain authorization is required.",
                    code="scope_authorization_denied",
                )
            if target_hostname not in (authorization.authorized_hostnames or []):
                raise ConflictError(
                    "The hostname is not on the authorization allowlist.",
                    code="scope_authorization_denied",
                )
            if target_hostname not in (policy.allowed_hostnames or []):
                raise ConflictError(
                    "The hostname is not on the pinned scope allowlist.",
                    code="scope_authorization_denied",
                )
            return
        if execution_mode == AUTHORIZED_LIVE_MODE:
            if adapter_id != AUTHORIZED_LIVE_ADAPTER_ID or local_fixture_id is not None:
                raise ConflictError(
                    "The authorized live adapter is not allowlisted.",
                    code="adapter_unavailable",
                )
            if not target_hostname:
                raise ConflictError(
                    "The authorized target hostname is missing.",
                    code="scope_authorization_denied",
                )
            if authorization is None or authorization.ownership_verification_status != "verified":
                raise ConflictError(
                    "A reviewer-verified domain authorization is required.",
                    code="scope_authorization_denied",
                )
            if target_hostname not in (authorization.authorized_hostnames or []):
                raise ConflictError(
                    "The hostname is not on the authorization allowlist.",
                    code="scope_authorization_denied",
                )
            if target_hostname not in (policy.allowed_hostnames or []):
                raise ConflictError(
                    "The hostname is not on the pinned scope allowlist.",
                    code="scope_authorization_denied",
                )
            return
        if execution_mode == "authorized_architecture":
            if adapter_id != AUTHORIZED_ADAPTER_ID or local_fixture_id is not None:
                raise ConflictError(
                    "The authorized architecture mode is governance-only.",
                    code="adapter_unavailable",
                )
            return
        raise ConflictError("Execution mode is not supported.", code="invalid_run_profile")

    def revalidate_run(
        self, run: AssessmentRun
    ) -> tuple[Target, ScopePolicy, AssessmentAuthorization | None]:
        assessment = self.assessments.get_by_id_for_update(
            run.assessment_id, workspace_id=run.workspace_id
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        policy = self.policies.get_by_id_for_update(
            run.scope_policy_id, workspace_id=run.workspace_id
        )
        if policy is None:
            raise ConflictError(
                "Pinned scope policy no longer exists.",
                code="scope_authorization_denied",
            )
        target_hostname = (
            run.target_hostname
            if run.execution_mode in ("authorized_config", AUTHORIZED_LIVE_MODE)
            else None
        )
        target, policy, authorization = self._revalidate_scope(
            assessment,
            policy,
            target_hostname=target_hostname,
            required_evidence_type=(
                "local_fixture_consent" if run.execution_mode == "controlled_local" else None
            ),
            allow_http_target=(run.execution_mode == AUTHORIZED_LIVE_MODE),
        )
        if policy.id != run.scope_policy_id or policy.version != run.scope_policy_version:
            raise ConflictError(
                "Run scope snapshot no longer matches the pinned scope policy.",
                code="scope_authorization_denied",
            )
        if (authorization.id if authorization else None) != run.authorization_id:
            raise ConflictError(
                "Run authorization snapshot no longer matches the current authorization.",
                code="scope_authorization_denied",
            )
        if run.execution_mode == "authorized_config":
            try:
                current_hostname = self._https_homepage_hostname(target.base_url)
            except ValueError as exc:
                raise ConflictError(
                    "The target is no longer a valid HTTPS homepage.",
                    code="scope_authorization_denied",
                ) from exc
            if current_hostname != run.target_hostname:
                raise ConflictError(
                    "The target hostname changed after the run was pinned.",
                    code="scope_authorization_denied",
                )
        elif run.execution_mode == AUTHORIZED_LIVE_MODE:
            try:
                current_hostname = self._live_target_hostname(target.base_url)
            except ValueError as exc:
                raise ConflictError(
                    "The target is no longer a valid HTTP/HTTPS URL.",
                    code="scope_authorization_denied",
                ) from exc
            if current_hostname != run.target_hostname:
                raise ConflictError(
                    "The target hostname changed after the run was pinned.",
                    code="scope_authorization_denied",
                )
        self._validate_execution_mode_context(
            execution_mode=run.execution_mode,
            adapter_id=run.adapter_id,
            local_fixture_id=run.local_fixture_id,
            target_hostname=run.target_hostname,
            policy=policy,
            authorization=authorization,
        )
        return target, policy, authorization

    def _check_stale(
        self,
        *,
        run: AssessmentRun,
        expected_revision: int | None,
        expected_updated_at: datetime | None,
        actor: User,
    ) -> None:
        if expected_revision is not None and expected_revision != run.revision:
            self.audit.record_event(
                event_type="run.stale",
                resource_type="assessment_run",
                resource_id=str(run.id),
                action="update",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                correlation_id=run.correlation_id,
                metadata={
                    "expected_revision": expected_revision,
                    "actual_revision": run.revision,
                },
                strict=True,
            )
            raise ConflictError(
                "Assessment run changed since it was loaded.",
                code="stale_resource",
            )
        if expected_updated_at is not None:
            expected = expected_updated_at.astimezone(UTC)
            actual = run.updated_at.astimezone(UTC)
            if expected != actual:
                raise ConflictError(
                    "Assessment run changed since it was loaded.",
                    code="stale_resource",
                )

    def _denied(
        self,
        *,
        event_type: str,
        run: AssessmentRun,
        actor: User,
        reason: str,
        metadata: dict | None = None,
    ) -> None:
        payload = {"reason": reason}
        if metadata:
            payload.update(metadata)
        self.audit.record_event(
            event_type=event_type,
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="create" if event_type.startswith("run.create") else "review",
            outcome=AuditOutcome.DENIED,
            actor=actor,
            correlation_id=run.correlation_id,
            metadata=payload,
            strict=True,
        )

    def _record_event(
        self,
        *,
        run: AssessmentRun,
        event_type: str,
        previous_status: AssessmentRunStatus | None,
        new_status: AssessmentRunStatus,
        actor: User,
        payload: dict | None = None,
    ) -> None:
        now = datetime.now(UTC)
        event_count = int(
            self.db.scalar(
                select(func.count()).select_from(RunEvent).where(RunEvent.run_id == run.id)
            )
            or 0
        )
        self.runs.add_event(
            run=run,
            sequence_no=event_count + 1,
            event_type=event_type,
            previous_status=previous_status,
            new_status=new_status,
            actor_id=actor.id,
            correlation_id=run.correlation_id,
            payload=sanitize_mapping(payload or {}),
            created_at=now,
        )

    def _read(self, run: AssessmentRun) -> AssessmentRunRead:
        assessment = self.assessments.get_by_id(
            run.assessment_id, workspace_id=run.workspace_id
        )
        target_id = assessment.target_id if assessment else None
        assessment_name = assessment.name if assessment else None
        data = {
            col: getattr(run, col)
            for col in (
                "id",
                "assessment_id",
                "run_number",
                "status",
                "revision",
                "created_by",
                "submitted_by",
                "approved_by",
                "approved_at",
                "scope_policy_id",
                "scope_policy_version",
                "authorization_id",
                "execution_mode",
                "adapter_id",
                "local_fixture_id",
                "selected_modules",
                "target_hostname",
                "profile_id",
                "profile_version",
                "synthetic_fixture_id",
                "plan_hash",
                "correlation_id",
                "idempotency_key",
                "current_attempt",
                "requested_at",
                "queued_at",
                "started_at",
                "paused_at",
                "cancelling_at",
                "cancelled_at",
                "completed_at",
                "deadline_at",
                "cancel_reason",
                "failure_code",
                "result_summary",
                "created_at",
                "updated_at",
            )
        }
        data["assessment_name"] = assessment_name
        data["target_id"] = target_id
        return AssessmentRunRead.model_validate(data)

    def create_draft(
        self,
        assessment_id,
        payload: AssessmentRunCreate,
        actor: User,
    ) -> AssessmentRun:
        assessment = self.assessments.get_by_id_for_update(
            assessment_id, workspace_id=self.workspace_id
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        if assessment.status not in (AssessmentStatus.APPROVED, AssessmentStatus.IN_PROGRESS):
            raise ConflictError(
                "Assessment runs require an approved or in-progress assessment record.",
                code="invalid_run_transition",
            )

        policy = self.policies.get_by_id_for_update(
            assessment.scope_policy_id, workspace_id=self.workspace_id
        )
        if policy is None:
            raise ConflictError(
                "Assessment has no pinned scope policy.",
                code="scope_authorization_denied",
            )
        try:
            execution_mode = payload.execution_mode
            target_hostname = None
            if execution_mode == "authorized_config":
                target_candidate = self.targets.get_by_id_for_update(
                    assessment.target_id, workspace_id=self.workspace_id
                )
                if target_candidate is None:
                    raise ConflictError(
                        "Pinned target no longer exists.",
                        code="scope_authorization_denied",
                    )
                try:
                    target_hostname = self._https_homepage_hostname(target_candidate.base_url)
                except ValueError as exc:
                    raise ConflictError(
                        "Authorized configuration runs require a fixed HTTPS homepage.",
                        code="scope_authorization_denied",
                    ) from exc
            elif execution_mode == AUTHORIZED_LIVE_MODE:
                target_candidate = self.targets.get_by_id_for_update(
                    assessment.target_id, workspace_id=self.workspace_id
                )
                if target_candidate is None:
                    raise ConflictError(
                        "Pinned target no longer exists.",
                        code="scope_authorization_denied",
                    )
                try:
                    target_hostname = self._live_target_hostname(target_candidate.base_url)
                except ValueError as exc:
                    raise ConflictError(
                        "Authorized live runs require a valid HTTP/HTTPS target URL.",
                        code="scope_authorization_denied",
                    ) from exc
            target, policy, authorization = self._revalidate_scope(
                assessment,
                policy,
                target_hostname=target_hostname,
                required_evidence_type=(
                    "local_fixture_consent" if execution_mode == "controlled_local" else None
                ),
                allow_http_target=(execution_mode == AUTHORIZED_LIVE_MODE),
            )
            adapter_id = (
                LOCAL_ADAPTER_ID
                if execution_mode == "controlled_local"
                else AUTHORIZED_CONFIG_ADAPTER_ID
                if execution_mode == "authorized_config"
                else AUTHORIZED_LIVE_ADAPTER_ID
                if execution_mode == AUTHORIZED_LIVE_MODE
                else AUTHORIZED_ADAPTER_ID
                if execution_mode == "authorized_architecture"
                else "synthetic.fixture.v1"
            )
            self._validate_execution_mode_context(
                execution_mode=execution_mode,
                adapter_id=adapter_id,
                local_fixture_id=payload.local_fixture_id,
                target_hostname=target_hostname,
                policy=policy,
                authorization=authorization,
            )
        except ConflictError as exc:
            # Build a temporary correlation for audit even before run creation.
            correlation_id = get_correlation_id()
            self.audit.record_event(
                event_type="run.create_denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="create",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                correlation_id=correlation_id,
                metadata={"reason": exc.message},
                strict=True,
            )
            raise

        if payload.expected_assessment_updated_at is not None:
            expected = payload.expected_assessment_updated_at.astimezone(UTC)
            actual = assessment.updated_at.astimezone(UTC)
            if expected != actual:
                raise ConflictError(
                    "Assessment changed since it was loaded.",
                    code="stale_resource",
                )

        if execution_mode == "synthetic":
            fixture_id = (
                payload.synthetic_fixture_id or payload.fixture_id or "default-synthetic-fixture"
            )
            fixture_id = sanitize_string(fixture_id.strip(), max_length=128)
            profile_id = sanitize_string(payload.profile_id.strip(), max_length=64)
            profile_version = sanitize_string(payload.profile_version.strip(), max_length=32)
            local_fixture_id = None
        else:
            fixture_id = "not_applicable"
            profile_id = execution_mode
            profile_version = "1"
            local_fixture_id = payload.local_fixture_id

        if execution_mode == AUTHORIZED_LIVE_MODE:
            if payload.selected_modules is not None:
                normalized_modules = list(
                    dict.fromkeys(m.strip() for m in payload.selected_modules if m.strip())
                )
                if not normalized_modules or any(
                    m not in UNIVERSAL_MODULES for m in normalized_modules
                ):
                    raise ConflictError(
                        "Selected modules are not allowlisted for authorized live execution.",
                        code="invalid_run_profile",
                    )
                selected_modules: list[str] | None = normalized_modules
            else:
                selected_modules = list(UNIVERSAL_MODULES.keys())
        elif payload.selected_modules is not None:
            raise ConflictError(
                "selected_modules is only supported for authorized_live runs.",
                code="invalid_run_profile",
            )
        else:
            selected_modules = None

        plan_hash = self._canonical_plan_hash(
            assessment_id=assessment.id,
            target_id=target.id,
            scope_policy_id=policy.id,
            scope_policy_version=policy.version,
            authorization_id=authorization.id if authorization else None,
            target_hostname=target_hostname,
            execution_mode=execution_mode,
            adapter_id=adapter_id,
            local_fixture_id=local_fixture_id,
            profile_id=profile_id,
            profile_version=profile_version,
            synthetic_fixture_id=fixture_id,
            selected_modules=selected_modules,
        )

        idempotency_key = payload.idempotency_key or f"run-{uuid4().hex}"
        existing = self.runs.get_by_idempotency_key(
            idempotency_key, workspace_id=self.workspace_id
        )
        if existing is not None:
            if (
                existing.assessment_id == assessment.id
                and existing.profile_id == profile_id
                and existing.profile_version == profile_version
                and existing.synthetic_fixture_id == fixture_id
                and existing.execution_mode == execution_mode
                and existing.adapter_id == adapter_id
                and existing.local_fixture_id == local_fixture_id
                and existing.target_hostname == target_hostname
                and existing.plan_hash == plan_hash
            ):
                self.audit.record_event(
                    event_type="run.create.idempotent",
                    resource_type="assessment_run",
                    resource_id=str(existing.id),
                    action="create",
                    outcome=AuditOutcome.SUCCESS,
                    actor=actor,
                    correlation_id=existing.correlation_id,
                    metadata={"idempotency_key": idempotency_key, "deduplicated": True},
                    strict=True,
                    deduplicate=True,
                )
                return existing
            raise ConflictError(
                "Idempotency key is already used by a different run plan.",
                code="idempotency_key_conflict",
            )

        correlation_id = get_correlation_id()
        now = datetime.now(UTC)
        run_number = self.runs.get_max_run_number(
            assessment.id, workspace_id=self.workspace_id
        ) + 1
        run = self.runs.create(
            workspace_id=self.workspace_id,
            assessment_id=assessment.id,
            run_number=run_number,
            created_by=actor.id,
            submitted_by=actor.id,
            scope_policy_id=policy.id,
            scope_policy_version=policy.version,
            authorization_id=authorization.id if authorization else None,
            target_hostname=target_hostname,
            execution_mode=execution_mode,
            adapter_id=adapter_id,
            local_fixture_id=local_fixture_id,
            selected_modules=selected_modules,
            profile_id=profile_id,
            profile_version=profile_version,
            synthetic_fixture_id=fixture_id,
            plan_hash=plan_hash,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
            requested_at=now,
        )
        self._record_event(
            run=run,
            event_type="run.created",
            previous_status=None,
            new_status=AssessmentRunStatus.DRAFT,
            actor=actor,
            payload={
                "assessment_id": str(assessment.id),
                "scope_policy_id": str(policy.id),
                "scope_policy_version": policy.version,
                "authorization_id": str(authorization.id) if authorization else None,
                "execution_mode": execution_mode,
                "adapter_id": adapter_id,
                "local_fixture_id": local_fixture_id,
                "selected_modules": selected_modules,
                "target_hostname": target_hostname,
                "profile_id": profile_id,
                "profile_version": profile_version,
                "plan_hash": plan_hash,
                "revision": 1,
            },
        )
        self.audit.record_event(
            event_type="run.created",
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            correlation_id=correlation_id,
            metadata={
                "assessment_id": str(assessment.id),
                "scope_policy_id": str(policy.id),
                "scope_policy_version": policy.version,
                "authorization_id": str(authorization.id) if authorization else None,
                "execution_mode": execution_mode,
                "adapter_id": adapter_id,
                "local_fixture_id": local_fixture_id,
                "selected_modules": selected_modules,
                "target_hostname": target_hostname,
                "profile_id": profile_id,
                "profile_version": profile_version,
                "plan_hash": plan_hash,
                "revision": 1,
                "idempotency_key": idempotency_key,
            },
            strict=True,
        )
        self.db.refresh(run)
        return run

    def get_run(self, run_id) -> AssessmentRun:
        run = self.runs.get_by_id(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        return run

    def get_run_detail(self, run_id) -> AssessmentRunDetailRead:
        run = self.get_run(run_id)
        assessment = self.assessments.get_by_id(
            run.assessment_id, workspace_id=run.workspace_id
        )
        target = assessment.target if assessment else None
        base = self._read(run)
        latest = self.runs.get_latest_approval(run.id)
        return AssessmentRunDetailRead.model_validate(
            {
                **base.model_dump(),
                "assessment_name": assessment.name if assessment else "",
                "target_name": target.name if target else "",
                "latest_approval": (
                    RunApprovalRead.model_validate(latest) if latest is not None else None
                ),
            }
        )

    def list_runs(
        self,
        *,
        assessment_id=None,
        target_id=None,
        status: AssessmentRunStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedAssessmentRunsResponse:
        items, total = self.runs.list_runs(
            workspace_id=self.workspace_id,
            assessment_id=assessment_id,
            target_id=target_id,
            status=status,
            limit=limit,
            offset=offset,
        )
        return PaginatedAssessmentRunsResponse(
            items=[self._read(run) for run in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def submit_run(
        self,
        run_id,
        payload: AssessmentRunSubmit,
        actor: User,
    ) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=actor,
        )
        if run.status != AssessmentRunStatus.DRAFT:
            raise ConflictError(
                f"Cannot submit a run in {run.status.value} state.",
                code="invalid_run_transition",
            )
        try:
            self.revalidate_run(run)
        except ConflictError as exc:
            self._denied(
                event_type="run.submit_denied",
                run=run,
                actor=actor,
                reason=exc.message,
                metadata={"pinned_scope_policy_id": str(run.scope_policy_id)},
            )
            raise

        previous = run.status
        run.status = AssessmentRunStatus.PENDING_APPROVAL
        run.submitted_by = actor.id
        run.revision += 1
        run.updated_at = datetime.now(UTC)
        self.runs.save(run)
        self._record_event(
            run=run,
            event_type="run.submitted",
            previous_status=previous,
            new_status=run.status,
            actor=actor,
            payload={
                "revision": run.revision,
                "plan_hash": run.plan_hash,
                "scope_policy_id": str(run.scope_policy_id),
                "scope_policy_version": run.scope_policy_version,
                "authorization_id": str(run.authorization_id) if run.authorization_id else None,
                "rationale_length": len(payload.rationale) if payload.rationale else 0,
            },
        )
        self.audit.record_event(
            event_type="run.submitted",
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="submit",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            correlation_id=run.correlation_id,
            metadata={
                "revision": run.revision,
                "plan_hash": run.plan_hash,
                "scope_policy_id": str(run.scope_policy_id),
                "scope_policy_version": run.scope_policy_version,
                "rationale_length": len(payload.rationale) if payload.rationale else 0,
            },
            strict=True,
        )
        self.db.refresh(run)
        return run

    def review_run(
        self,
        run_id,
        payload: RunApprovalRequest,
        admin: User,
    ) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=admin,
        )
        if run.status != AssessmentRunStatus.PENDING_APPROVAL:
            raise ConflictError(
                f"Only runs pending approval can be reviewed (status={run.status.value}).",
                code="invalid_run_transition",
            )
        if run.created_by == admin.id or run.submitted_by == admin.id:
            self.audit.record_event(
                event_type="run.review_self_approval_denied",
                resource_type="assessment_run",
                resource_id=str(run.id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=admin,
                correlation_id=run.correlation_id,
                metadata={
                    "run_created_by": str(run.created_by),
                    "run_submitted_by": str(run.submitted_by),
                },
                strict=True,
            )
            raise AuthorizationError("Run creators and submitters cannot approve or reject it.")

        if payload.plan_hash is not None and payload.plan_hash != run.plan_hash:
            raise ConflictError(
                "Submitted plan hash does not match the immutable run plan.",
                code="stale_resource",
            )
        try:
            target, policy, authorization = self.revalidate_run(run)
        except ConflictError as exc:
            self._denied(
                event_type=f"run.{payload.decision}_denied",
                run=run,
                actor=admin,
                reason=exc.message,
                metadata={"pinned_scope_policy_id": str(run.scope_policy_id)},
            )
            raise

        now = datetime.now(UTC)
        valid_until = policy.expires_at.astimezone(UTC)
        if authorization is not None:
            valid_until = min(valid_until, authorization.valid_until.astimezone(UTC))

        previous = run.status
        if payload.decision == "reject":
            decision = RunApprovalDecision.REJECTED
            event_type = "run.rejected"
            run.status = AssessmentRunStatus.REJECTED
        else:
            decision = RunApprovalDecision.APPROVED
            event_type = "run.approved"
            run.status = AssessmentRunStatus.APPROVED
            run.approved_by = admin.id
            run.approved_at = now
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)

        latest = self.runs.get_latest_approval(run.id)
        decision_number = (latest.decision_number + 1) if latest else 1
        self.runs.add_approval(
            run=run,
            decision=decision,
            submitted_by=run.submitted_by,
            reviewer_id=admin.id,
            rationale=payload.rationale or "",
            valid_until=valid_until,
            created_at=now,
            reviewed_at=now,
            decision_number=decision_number,
        )
        self._record_event(
            run=run,
            event_type=event_type,
            previous_status=previous,
            new_status=run.status,
            actor=admin,
            payload={
                "revision": run.revision,
                "decision": payload.decision,
                "plan_hash": run.plan_hash,
                "scope_policy_id": str(run.scope_policy_id),
                "scope_policy_version": run.scope_policy_version,
                "authorization_id": str(run.authorization_id) if run.authorization_id else None,
                "valid_until": valid_until.isoformat(),
                "rationale_length": len(payload.rationale or ""),
            },
        )
        self.audit.record_event(
            event_type=event_type,
            resource_type="assessment_run",
            resource_id=str(run.id),
            action=payload.decision,
            outcome=AuditOutcome.SUCCESS,
            actor=admin,
            correlation_id=run.correlation_id,
            metadata={
                "revision": run.revision,
                "decision": payload.decision,
                "plan_hash": run.plan_hash,
                "scope_policy_id": str(run.scope_policy_id),
                "scope_policy_version": run.scope_policy_version,
                "authorization_id": str(run.authorization_id) if run.authorization_id else None,
                "valid_until": valid_until.isoformat(),
                "rationale_length": len(payload.rationale or ""),
            },
            strict=True,
        )
        self.db.refresh(run)
        return run

    def cancel_run(
        self,
        run_id,
        payload: AssessmentRunCancellationRequest,
        actor: User,
    ) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=actor,
        )
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=actor,
        )
        if run.status in (
            AssessmentRunStatus.COMPLETED,
            AssessmentRunStatus.FAILED,
            AssessmentRunStatus.CANCELLED,
            AssessmentRunStatus.EXPIRED,
            AssessmentRunStatus.REJECTED,
        ):
            raise ConflictError(
                f"Cannot cancel a run in {run.status.value} state.",
                code="invalid_run_transition",
            )
        previous = run.status
        now = datetime.now(UTC)
        if run.status == AssessmentRunStatus.RUNNING:
            run.status = AssessmentRunStatus.CANCELLING
            run.cancelling_at = now
            event_type = "run.cancellation_requested"
        else:
            run.status = AssessmentRunStatus.CANCELLED
            run.cancelled_at = now
            run.completed_at = now
            run.result_summary = {
                "status": "cancelled",
                "execution_mode": run.execution_mode,
                "adapter_id": run.adapter_id,
                "provenance": "not_executed",
                "request_count": 0,
                "network_interaction": False,
                "completed_at": now.isoformat(),
            }
            event_type = "run.cancelled"
        run.cancel_reason = payload.reason
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_event(
            run=run,
            event_type=event_type,
            previous_status=previous,
            new_status=run.status,
            actor=actor,
            payload={
                "execution_mode": run.execution_mode,
                "reason_length": len(payload.reason),
            },
        )
        self.audit.record_event(
            event_type=event_type,
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="cancel",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            correlation_id=run.correlation_id,
            metadata={
                "execution_mode": run.execution_mode,
                "previous_status": previous.value,
                "new_status": run.status.value,
                "reason_length": len(payload.reason),
            },
            strict=True,
        )
        self.db.refresh(run)
        return run

    def recover_stale_run(
        self,
        run_id: UUID,
        payload: AssessmentRunStaleRecoveryRequest,
        *,
        admin: User,
        worker_inactive: bool,
    ) -> AssessmentRun:
        if admin.role != UserRole.ADMIN:
            raise AuthorizationError("Only administrators may recover stale runs.")
        if not worker_inactive:
            raise ConflictError(
                "The controlled-local task is still active or queued.",
                code="run_worker_active",
            )

        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        if run.execution_mode != "controlled_local" or run.status != AssessmentRunStatus.RUNNING:
            raise ConflictError(
                "Only a running controlled-local fixture run can be recovered.",
                code="invalid_run_recovery",
            )

        now = datetime.now(UTC)
        if (
            run.deadline_at is None
            or run.deadline_at + STALE_RUN_RECOVERY_GRACE > now
        ):
            raise ConflictError(
                "The run deadline and recovery grace period have not both expired.",
                code="run_deadline_not_expired",
            )

        previous = run.status
        run.status = AssessmentRunStatus.FAILED
        run.failure_code = STALE_RUN_RECOVERY_FAILURE_CODE
        run.completed_at = now
        run.updated_at = now
        run.revision += 1
        run.result_summary = {
            "status": "failed",
            "failure_code": STALE_RUN_RECOVERY_FAILURE_CODE,
            "execution_mode": run.execution_mode,
            "adapter_id": run.adapter_id,
            "provenance": "controlled_local_fixture",
            "request_count": None,
            "network_interaction": "unknown",
            "result_persistence": "not_committed",
            "recovered_at": now.isoformat(),
        }
        self.runs.save(run)
        self._record_event(
            run=run,
            event_type="run.stale_recovered",
            previous_status=previous,
            new_status=run.status,
            actor=admin,
            payload={
                "failure_code": STALE_RUN_RECOVERY_FAILURE_CODE,
                "worker_inactive_confirmed": True,
                "deadline_expired_seconds": int((now - run.deadline_at).total_seconds()),
                "reason_length": len(payload.reason),
            },
        )
        self.audit.record_event(
            event_type="run.stale_recovered",
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="recover",
            outcome=AuditOutcome.SUCCESS,
            actor=admin,
            correlation_id=run.correlation_id,
            metadata={
                "failure_code": STALE_RUN_RECOVERY_FAILURE_CODE,
                "execution_mode": run.execution_mode,
                "reason": payload.reason,
            },
            strict=True,
        )
        self.db.refresh(run)
        return run

    def pause_run(
        self,
        run_id,
        payload: AssessmentRunPauseResumeRequest,
        actor: User,
    ) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=actor,
        )
        if run.status not in (AssessmentRunStatus.RUNNING, AssessmentRunStatus.DISPATCHING):
            raise ConflictError(
                f"Cannot pause a run in {run.status.value} state.",
                code="invalid_run_transition",
            )
        previous = run.status
        now = datetime.now(UTC)
        run.status = AssessmentRunStatus.PAUSED
        run.paused_at = now
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_event(
            run=run,
            event_type="run.paused",
            previous_status=previous,
            new_status=run.status,
            actor=actor,
            payload={"execution_mode": run.execution_mode},
        )
        self.audit.record_event(
            event_type="run.paused",
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="pause",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            correlation_id=run.correlation_id,
            metadata={"previous_status": previous.value, "execution_mode": run.execution_mode},
            strict=True,
        )
        self.db.refresh(run)
        return run

    def resume_run(
        self,
        run_id,
        payload: AssessmentRunPauseResumeRequest,
        actor: User,
    ) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        self._check_stale(
            run=run,
            expected_revision=payload.expected_revision,
            expected_updated_at=payload.expected_updated_at,
            actor=actor,
        )
        if run.status != AssessmentRunStatus.PAUSED:
            raise ConflictError(
                f"Cannot resume a run in {run.status.value} state.",
                code="invalid_run_transition",
            )
        self.revalidate_run(run)
        previous = run.status
        now = datetime.now(UTC)
        run.status = AssessmentRunStatus.RUNNING
        run.paused_at = None
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_event(
            run=run,
            event_type="run.resumed",
            previous_status=previous,
            new_status=run.status,
            actor=actor,
            payload={"execution_mode": run.execution_mode},
        )
        self.audit.record_event(
            event_type="run.resumed",
            resource_type="assessment_run",
            resource_id=str(run.id),
            action="resume",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            correlation_id=run.correlation_id,
            metadata={"previous_status": previous.value, "execution_mode": run.execution_mode},
            strict=True,
        )
        self.db.refresh(run)
        return run

    def list_events(
        self,
        run_id,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> PaginatedRunEventsResponse:
        run = self.get_run(run_id)
        events, total = self.runs.list_events(run.id, limit=limit, offset=offset)
        return PaginatedRunEventsResponse(
            items=[RunEventRead.model_validate(event) for event in events],
            total=total,
            limit=limit,
            offset=offset,
        )
