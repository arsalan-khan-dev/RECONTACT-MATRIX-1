"""Centralized, fail-closed ScopeGovernanceService (pure internal simulation only).

This module intentionally performs ZERO network I/O and ZERO DNS resolution.
"""

import ipaddress
import posixpath
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_log import AuditOutcome
from app.models.scope_policy import (
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)
from app.models.target import TargetStatus
from app.models.user import User
from app.repositories.scope_policy_repository import ScopePolicyRepository
from app.repositories.target_repository import TargetRepository
from app.schemas.scope_governance import ScopeDecisionRead, ScopeEvaluationRequest
from app.services.audit_service import AuditService

_INFRASTRUCTURE_DENYLIST_HOSTS = frozenset(
    {
        "localhost",
        "postgres",
        "redis",
        "backend",
        "frontend",
        "zap",
        "127.0.0.1",
        "0.0.0.0",
        "::1",
        "169.254.169.254",
    }
)


def _is_infrastructure_protected(host_without_port: str) -> bool:
    """Return True if host matches protected platform or metadata infrastructure."""
    lowered = host_without_port.strip("[]").lower()
    if lowered in _INFRASTRUCTURE_DENYLIST_HOSTS:
        return True
    try:
        ip = ipaddress.ip_address(lowered)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast


def _canonicalize_simulated_url(
    raw_url: str,
) -> tuple[str, str, str] | None:
    """Syntactically parse and normalize URL into (host_only, host_port, norm_path)."""
    cleaned = raw_url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return None
    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
        return None

    try:
        host_only = parts.hostname.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return None

    port = parts.port
    default_port = 80 if scheme == "http" else 443
    host_port = f"{host_only}:{port}" if port and port != default_port else host_only

    raw_path = parts.path or "/"
    norm_path = posixpath.normpath(raw_path)
    if not norm_path.startswith("/"):
        norm_path = f"/{norm_path}"
    if raw_path.endswith("/") and norm_path != "/":
        norm_path = f"{norm_path}/"

    return host_only, host_port, norm_path


def _path_matches_rule(path: str, rule: str) -> bool:
    """Match normalized path against a prefix rule on segment boundaries."""
    if rule == "/":
        return True
    trimmed = rule.rstrip("/")
    return path == trimmed or path.startswith(f"{trimmed}/")


class ScopeGovernanceService:
    """Fail-closed policy evaluator operating strictly on DB metadata and simulated inputs."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.workspace_id = workspace_id
        self.targets = TargetRepository(db)
        self.policies = ScopePolicyRepository(db)
        self.audit = audit_service or AuditService(db)

    def evaluate_simulated(
        self,
        target_id: UUID,
        payload: ScopeEvaluationRequest,
        actor: User | None = None,
    ) -> ScopeDecisionRead:
        """Evaluate simulated request metadata against target and scope policy rules."""
        evaluated_at = datetime.now(UTC)

        parsed = _canonicalize_simulated_url(payload.simulated_url)
        if parsed is None:
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_INVALID_REQUEST_METADATA",
                message="Simulated URL must be a valid syntactic http/https URL.",
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        host_only, host_port, norm_path = parsed
        lab_id = (
            payload.simulated_lab_identifier.strip().lower()
            if payload.simulated_lab_identifier
            else host_port
        )

        if _is_infrastructure_protected(host_only) or _is_infrastructure_protected(
            lab_id.split(":")[0]
        ):
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_INFRASTRUCTURE_PROTECTED",
                message=(
                    "Protected platform or infrastructure identifier is unconditionally denied."
                ),
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        target = self.targets.get_by_id(
            target_id,
            workspace_id=self.workspace_id,
        )
        if target is None:
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_TARGET_NOT_FOUND",
                message="Target does not exist.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        if target.status != TargetStatus.ACTIVE:
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_TARGET_NOT_ACTIVE",
                message=f"Target is not active (status={target.status.value}).",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        if not target.authorization_confirmed:
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_TARGET_AUTHORIZATION_UNCONFIRMED",
                message="Target authorization has not been confirmed.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        policy: ScopePolicy | None = self.policies.get_active_for_target(
            target.id,
            workspace_id=self.workspace_id,
        )
        if policy is None:
            return self._record_decision(
                target_id=target_id,
                allowed=False,
                reason_code="DENY_NO_ACTIVE_POLICY",
                message="No active scope policy is configured for this target.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        effective_auth_status = (
            payload.simulated_authorization_status or policy.authorization_status
        )
        effective_policy_status = payload.simulated_policy_status or policy.policy_status

        if effective_auth_status == ScopeAuthorizationStatus.REVOKED:
            return self._record_decision(
                target_id=target_id,
                policy_id=policy.id,
                policy_version=policy.version,
                allowed=False,
                reason_code="DENY_POLICY_REVOKED",
                message="Scope policy authorization has been revoked.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        if effective_auth_status == ScopeAuthorizationStatus.EXPIRED or (
            policy.expires_at.astimezone(UTC) <= evaluated_at
        ):
            return self._record_decision(
                target_id=target_id,
                policy_id=policy.id,
                policy_version=policy.version,
                allowed=False,
                reason_code="DENY_POLICY_EXPIRED",
                message="Scope policy authorization has expired.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        if effective_auth_status != ScopeAuthorizationStatus.APPROVED:
            return self._record_decision(
                target_id=target_id,
                policy_id=policy.id,
                policy_version=policy.version,
                allowed=False,
                reason_code="DENY_POLICY_NOT_APPROVED",
                message=f"Scope policy is not approved (status={effective_auth_status.value}).",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        if effective_policy_status != ScopePolicyStatus.ACTIVE:
            return self._record_decision(
                target_id=target_id,
                policy_id=policy.id,
                policy_version=policy.version,
                allowed=False,
                reason_code="DENY_POLICY_INACTIVE",
                message=f"Scope policy is not active (status={effective_policy_status.value}).",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        allowed_ids = {item.lower() for item in (policy.allowed_lab_identifiers or [])}
        if not allowed_ids or (lab_id not in allowed_ids and host_port not in allowed_ids):
            return self._record_decision(
                target_id=target_id,
                policy_id=policy.id,
                policy_version=policy.version,
                allowed=False,
                reason_code="DENY_LAB_IDENTIFIER_OUT_OF_SCOPE",
                message="Simulated lab identifier is outside the policy allowlist.",
                normalized_host=host_port,
                normalized_path=norm_path,
                evaluated_at=evaluated_at,
                actor=actor,
                source_module=payload.source_module,
            )

        # Deny-wins evaluation on path rules
        for excluded in policy.excluded_paths or []:
            if _path_matches_rule(norm_path, excluded):
                return self._record_decision(
                    target_id=target_id,
                    policy_id=policy.id,
                    policy_version=policy.version,
                    allowed=False,
                    reason_code="DENY_PATH_EXCLUDED",
                    message="Simulated path matches an explicit policy exclusion.",
                    matched_rule=excluded,
                    normalized_host=host_port,
                    normalized_path=norm_path,
                    evaluated_at=evaluated_at,
                    actor=actor,
                    source_module=payload.source_module,
                )

        for allowed_prefix in policy.allowed_path_prefixes or []:
            if _path_matches_rule(norm_path, allowed_prefix):
                return self._record_decision(
                    target_id=target_id,
                    policy_id=policy.id,
                    policy_version=policy.version,
                    allowed=True,
                    reason_code="ALLOW_IN_SCOPE",
                    message="Simulated metadata satisfies target and scope policy rules.",
                    matched_rule=allowed_prefix,
                    normalized_host=host_port,
                    normalized_path=norm_path,
                    evaluated_at=evaluated_at,
                    actor=actor,
                    source_module=payload.source_module,
                )

        return self._record_decision(
            target_id=target_id,
            policy_id=policy.id,
            policy_version=policy.version,
            allowed=False,
            reason_code="DENY_PATH_NOT_PERMITTED",
            message="Simulated path does not match any permitted path prefix.",
            normalized_host=host_port,
            normalized_path=norm_path,
            evaluated_at=evaluated_at,
            actor=actor,
            source_module=payload.source_module,
        )

    def _record_decision(
        self,
        *,
        target_id: UUID,
        allowed: bool,
        reason_code: str,
        message: str,
        evaluated_at: datetime,
        actor: User | None,
        source_module: str,
        policy_id: UUID | None = None,
        policy_version: int | None = None,
        matched_rule: str | None = None,
        normalized_host: str | None = None,
        normalized_path: str | None = None,
    ) -> ScopeDecisionRead:
        self.audit.record_event(
            event_type="scope_governance.allowed" if allowed else "scope_governance.denied",
            resource_type="scope_governance",
            resource_id=str(target_id),
            action="evaluate_simulated",
            outcome=AuditOutcome.SUCCESS if allowed else AuditOutcome.DENIED,
            actor=actor,
            metadata={
                "is_simulation": True,
                "reason_code": reason_code,
                "policy_id": str(policy_id) if policy_id else None,
                "policy_version": policy_version,
                "matched_rule": matched_rule,
                "normalized_host": normalized_host,
                "normalized_path": normalized_path,
                "source_module": source_module,
            },
            strict=True,
        )
        return ScopeDecisionRead(
            allowed=allowed,
            reason_code=reason_code,
            message=message,
            target_id=target_id,
            policy_id=policy_id,
            policy_version=policy_version,
            matched_rule=matched_rule,
            normalized_host=normalized_host,
            normalized_path=normalized_path,
            evaluated_at=evaluated_at,
        )
