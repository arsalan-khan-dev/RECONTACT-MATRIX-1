"""Persistence and governance boundary for authorized live HTTP assessment runs."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment_run import AssessmentRun, AssessmentRunStatus
from app.models.finding import Finding
from app.models.finding_evidence import EvidenceType, FindingEvidence
from app.models.scope_policy import ScanIntensity, ScopeAuthorizationStatus, ScopePolicyStatus
from app.models.security_intelligence import FindingImportOrigin, FindingSource
from app.models.user import User
from app.schemas.security_intelligence import (
    EvidenceImportRecord,
    FindingImportCreate,
    FindingImportRecord,
)
from app.services.assessment_adapters import AdapterExecutionError
from app.services.assessment_run_service import AssessmentRunService
from app.services.authorized_live_adapter import AuthorizedLiveAdapter
from app.services.authorized_live_contract import (
    AUTHORIZED_LIVE_ADAPTER_ID,
    AUTHORIZED_LIVE_MODE,
    validate_authorized_live_run_payload,
)
from app.services.controlled_local_run_executor import (
    _append_event,
    _approval_is_current,
)
from app.services.evidence_service import compute_canonical_integrity_hash
from app.services.security_intelligence_service import (
    SecurityIntelligenceService,
    default_cvss31_vector_for_severity,
)
from app.services.universal_http_engine import (
    DEFAULT_ALLOWED_METHODS,
    MAX_REQUEST_TIMEOUT_SECONDS,
    MAX_RESPONSE_BYTES_LIMIT,
    HttpExecutionPolicy,
)

AUTHORIZED_LIVE_MAX_SECONDS = 60
_ADAPTER = AuthorizedLiveAdapter()

_PROVENANCE_CONFIDENCE_BASIS = {
    "live_observed": (
        "Observed directly in a bounded, scope-validated HTTP response from the authorized target."
    ),
    "inferred": (
        "Inferred from live HTTP response metadata or OpenAPI schema without active payload replay."
    ),
    "fixture_only": (
        "Derived from an offline or fixture-only OpenAPI specification; "
        "not observed on the live target."
    ),
}


def _evidence_type_for_provenance(evidence_provenance: str) -> EvidenceType:
    if evidence_provenance == "live_observed":
        return EvidenceType.HEADER_SNAPSHOT
    if evidence_provenance == "fixture_only":
        return EvidenceType.SCHEMA_REFERENCE
    return EvidenceType.CONFIGURATION_NOTE


def _store_observations(
    db: Session,
    *,
    run: AssessmentRun,
    result: dict[str, object],
) -> tuple[int, int]:
    if run.execution_mode != AUTHORIZED_LIVE_MODE:
        raise ValueError("Unsupported execution mode for authorized live observation persistence.")
    if run.authorization_id is None:
        raise ValueError("Authorized live results require a pinned authorization.")

    observations = result.get("observations")
    if not isinstance(observations, list):
        raise ValueError("Authorized live adapter returned an invalid observation collection.")
    if not observations:
        return 0, 0

    actor = db.get(User, run.approved_by or run.created_by)
    if actor is None:
        raise ValueError("Run approver/creator is unavailable for result provenance.")

    provenance_by_ref: dict[str, str] = {}
    records: list[FindingImportRecord] = []
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("Authorized live adapter returned an invalid observation.")

        evidence_ref = str(item["evidence_reference"])[:64]
        evidence_provenance = str(item.get("evidence_provenance") or "inferred")
        if evidence_provenance not in _PROVENANCE_CONFIDENCE_BASIS:
            evidence_provenance = "inferred"
        provenance_by_ref[evidence_ref] = evidence_provenance

        check_id_raw = item.get("check_id") or item.get("module_id")
        check_id = str(check_id_raw)[:120] if check_id_raw else None
        check_version = str(item["check_version"])[:32] if item.get("check_version") else None
        affected_component = str(item["affected_component"])[:255]
        affected_url = (
            str(item["affected_component"])[:2048] if item.get("affected_component") else None
        )
        observed_at = (
            datetime.fromisoformat(str(item["observed_at"]).replace("Z", "+00:00"))
            if item.get("observed_at")
            else None
        )

        evidence = EvidenceImportRecord(
            evidence_reference=evidence_ref,
            evidence_type=_evidence_type_for_provenance(evidence_provenance),
            description=str(item["evidence_description"])[:2000],
            check_id=check_id,
            check_version=check_version,
            affected_url=affected_url,
            observed_at=observed_at,
        )

        raw_cvss_vector = item.get("cvss_vector")
        severity_str = str(item["severity"])
        if raw_cvss_vector is not None:
            cvss_vector: str | None = str(raw_cvss_vector)
        elif severity_str.lower() != "info":
            cvss_vector = default_cvss31_vector_for_severity(severity_str)
        else:
            cvss_vector = None

        confidence_basis = str(
            item.get("confidence_basis") or _PROVENANCE_CONFIDENCE_BASIS[evidence_provenance]
        )

        records.append(
            FindingImportRecord(
                source_record_id=str(item["source_record_id"])[:120],
                title=str(item["title"])[:200],
                category=str(item["category"])[:100],
                severity=severity_str,
                affected_component=affected_component,
                check_id=check_id,
                check_version=check_version,
                affected_url=affected_url,
                observed_at=observed_at,
                description=str(item["description"])[:4000],
                remediation_guidance=str(item["remediation_guidance"])[:4000],
                cvss_vector=cvss_vector,
                confidence=str(item["confidence"]),
                confidence_basis=confidence_basis[:1000],
                evidence=[evidence],
            )
        )

    batch = SecurityIntelligenceService(
        db,
        workspace_id=run.workspace_id,
    ).import_findings(
        FindingImportCreate(
            assessment_id=run.assessment_id,
            origin=FindingImportOrigin.AUTHORIZED_IMPORT,
            source_name="authorized-live-http-v1",
            authorization_id=run.authorization_id,
            records=records,
        ),
        actor=actor,
    )
    sources = list(
        db.scalars(select(FindingSource).where(FindingSource.batch_id == batch.id)).all()
    )
    for source in sources:
        finding = db.get(Finding, source.finding_id)
        if finding is None:
            raise ValueError("Authorized live source points to a missing finding.")
        finding.execution_mode = run.execution_mode
        evidence_items = list(
            db.scalars(
                select(FindingEvidence).where(FindingEvidence.finding_id == finding.id)
            ).all()
        )
        for evidence_item in evidence_items:
            evidence_item.execution_mode = run.execution_mode
            mapped_provenance = provenance_by_ref.get(evidence_item.evidence_reference)
            if mapped_provenance is not None:
                evidence_item.provenance = mapped_provenance
            if evidence_item.integrity_hash is not None:
                evidence_item.integrity_hash = compute_canonical_integrity_hash(
                    evidence_reference=evidence_item.evidence_reference,
                    evidence_type=evidence_item.evidence_type,
                    description=evidence_item.description,
                    provenance=evidence_item.provenance,
                    origin=evidence_item.origin,
                    execution_mode=evidence_item.execution_mode,
                )
    db.flush()
    return batch.created_count, batch.linked_count


def _finish_failure(
    db: Session,
    *,
    run: AssessmentRun,
    code: str,
    now: datetime,
    attempt_number: int,
    request_count: int,
    commit_progress: bool,
    network_interaction: bool | None = None,
) -> dict[str, object]:
    previous = run.status
    summary: dict[str, object] = {
        "status": "failed",
        "execution_mode": run.execution_mode,
        "adapter_id": run.adapter_id,
        "provenance": "authorized_live_http",
        "actual_requests_made": request_count,
        "successful_requests": 0,
        "failed_requests": request_count,
        "skipped_requests": 0,
        "requests_executed": [],
        "live_evidence_count": 0,
        "inferred_count": 0,
        "fixture_only_count": 0,
        "checks": {},
        "network_interaction": (
            request_count > 0 if network_interaction is None else network_interaction
        ),
        "failure_code": code[:64],
        "completed_at": now.isoformat(),
    }
    run.status = AssessmentRunStatus.FAILED
    run.failure_code = code[:64]
    run.current_attempt = attempt_number
    run.completed_at = now
    run.result_summary = summary
    run.revision += 1
    run.updated_at = now
    _append_event(
        db,
        run=run,
        event_type="run.failed",
        previous_status=previous,
        payload={"attempt_number": attempt_number, "failure_code": code[:64]},
        created_at=now,
    )
    if commit_progress:
        db.commit()
    return summary


def _finish_cancelled(
    db: Session,
    *,
    run_id: UUID,
    attempt_number: int,
    request_count: int,
    commit_progress: bool,
    network_interaction: bool | None = None,
) -> dict[str, object]:
    db.expire_all()
    run = db.scalar(select(AssessmentRun).where(AssessmentRun.id == run_id).with_for_update())
    if run is None:
        raise ValueError("Authorized live run disappeared during cancellation.")
    if run.status == AssessmentRunStatus.CANCELLED and run.result_summary is not None:
        return run.result_summary
    now = datetime.now(UTC)
    previous = run.status
    run.status = AssessmentRunStatus.CANCELLED
    run.cancelled_at = now
    run.completed_at = now
    run.current_attempt = attempt_number
    summary: dict[str, object] = {
        "status": "cancelled",
        "execution_mode": run.execution_mode,
        "adapter_id": run.adapter_id,
        "provenance": "authorized_live_http",
        "actual_requests_made": request_count,
        "successful_requests": 0,
        "failed_requests": 0,
        "skipped_requests": 0,
        "requests_executed": [],
        "live_evidence_count": 0,
        "inferred_count": 0,
        "fixture_only_count": 0,
        "checks": {},
        "network_interaction": (
            request_count > 0 if network_interaction is None else network_interaction
        ),
        "completed_at": now.isoformat(),
    }
    run.result_summary = summary
    run.revision += 1
    run.updated_at = now
    _append_event(
        db,
        run=run,
        event_type="run.cancelled",
        previous_status=previous,
        payload={"attempt_number": attempt_number, "execution_mode": run.execution_mode},
        created_at=now,
    )
    if commit_progress:
        db.commit()
    return summary


def _build_http_execution_policy(
    *,
    base_url: str,
    allowed_lab_identifiers: list[str] | None,
    allowed_hostnames: list[str] | None,
    allowed_path_prefixes: list[str] | None,
    excluded_paths: list[str] | None,
    max_requests_per_sec: int,
    scan_intensity: ScanIntensity,
) -> HttpExecutionPolicy:
    parsed = urlsplit(base_url.strip())
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    if scheme not in {"http", "https"} or not hostname:
        raise ValueError("Target base_url must be a valid http:// or https:// URL.")
    port = parsed.port or (443 if scheme == "https" else 80)
    netloc = parsed.netloc.lower()
    host_port = f"{hostname}:{port}"

    lab_ids = frozenset(
        item.strip().lower()
        for item in (allowed_lab_identifiers or [])
        if isinstance(item, str) and item.strip()
    )
    allow_private_lab_hosts = bool(lab_ids and (netloc in lab_ids or host_port in lab_ids))

    if allowed_hostnames is not None and hostname not in {
        h.strip().lower() for h in allowed_hostnames if isinstance(h, str) and h.strip()
    }:
        raise ValueError("Target hostname is not on the scope policy allowlist.")

    max_requests = 10 if scan_intensity == ScanIntensity.CONSERVATIVE else 20

    return HttpExecutionPolicy(
        allowed_hostname=hostname,
        allowed_port=port,
        allowed_scheme=scheme,
        allowed_path_prefixes=tuple(allowed_path_prefixes or ["/"]),
        excluded_paths=tuple(excluded_paths or []),
        allowed_methods=DEFAULT_ALLOWED_METHODS,
        allow_private_lab_hosts=allow_private_lab_hosts,
        allowed_lab_identifiers=lab_ids,
        max_requests=max_requests,
        max_requests_per_sec=float(max_requests_per_sec),
        request_timeout_seconds=MAX_REQUEST_TIMEOUT_SECONDS,
        max_response_bytes=MAX_RESPONSE_BYTES_LIMIT,
    )


def execute_authorized_live_run(
    db: Session,
    payload: object,
    *,
    adapter: AuthorizedLiveAdapter = _ADAPTER,
    commit_progress: bool = True,
) -> dict[str, object]:
    """Validate governance, execute bounded live HTTP checks, and persist observations."""
    validated = validate_authorized_live_run_payload(payload)
    run_id = UUID(str(validated["run_id"]))
    workspace_id = UUID(str(validated["workspace_id"]))
    run = db.scalar(
        select(AssessmentRun)
        .where(
            AssessmentRun.id == run_id,
            AssessmentRun.workspace_id == workspace_id,
        )
        .with_for_update()
    )
    if run is None:
        raise ValueError("Authorized live run was not found.")
    if (
        run.execution_mode != AUTHORIZED_LIVE_MODE
        or run.adapter_id != AUTHORIZED_LIVE_ADAPTER_ID
        or run.target_hostname != validated["hostname"]
        or run.plan_hash != validated["plan_hash"]
        or run.correlation_id != validated["correlation_id"]
    ):
        raise ValueError("Authorized live dispatch payload does not match the stored run.")
    if run.status in (
        AssessmentRunStatus.COMPLETED,
        AssessmentRunStatus.FAILED,
        AssessmentRunStatus.CANCELLED,
    ):
        if run.result_summary is None:
            raise ValueError("Terminal authorized live run has no result summary.")
        return run.result_summary
    if run.status != AssessmentRunStatus.QUEUED:
        raise ValueError("Authorized live run is not queued.")

    now = datetime.now(UTC)
    attempt_number = int(validated["attempt_number"])
    if not _approval_is_current(run, db, now):
        return _finish_failure(
            db,
            run=run,
            code="scope_authorization_denied",
            now=now,
            attempt_number=attempt_number,
            request_count=0,
            commit_progress=commit_progress,
        )

    governance = AssessmentRunService(db, workspace_id=run.workspace_id)
    try:
        target, policy, authorization = governance.revalidate_run(run)
    except AppError as exc:
        return _finish_failure(
            db,
            run=run,
            code=exc.code,
            now=now,
            attempt_number=attempt_number,
            request_count=0,
            commit_progress=commit_progress,
        )

    if (
        authorization is None
        or authorization.ownership_verification_status != "verified"
        or policy.policy_status != ScopePolicyStatus.ACTIVE
        or policy.authorization_status != ScopeAuthorizationStatus.APPROVED
    ):
        return _finish_failure(
            db,
            run=run,
            code="scope_authorization_denied",
            now=now,
            attempt_number=attempt_number,
            request_count=0,
            commit_progress=commit_progress,
        )

    try:
        http_policy = _build_http_execution_policy(
            base_url=target.base_url,
            allowed_lab_identifiers=policy.allowed_lab_identifiers,
            allowed_hostnames=policy.allowed_hostnames,
            allowed_path_prefixes=policy.allowed_path_prefixes,
            excluded_paths=policy.excluded_paths,
            max_requests_per_sec=policy.max_requests_per_sec,
            scan_intensity=policy.scan_intensity,
        )
    except ValueError:
        return _finish_failure(
            db,
            run=run,
            code="invalid_execution_policy",
            now=now,
            attempt_number=attempt_number,
            request_count=0,
            commit_progress=commit_progress,
        )

    previous = run.status
    run.status = AssessmentRunStatus.RUNNING
    run.started_at = run.started_at or now
    run.current_attempt = attempt_number
    run.deadline_at = now + timedelta(seconds=AUTHORIZED_LIVE_MAX_SECONDS)
    _append_event(
        db,
        run=run,
        event_type="run.started",
        previous_status=previous,
        payload={
            "attempt_number": attempt_number,
            "execution_mode": run.execution_mode,
            "adapter_id": run.adapter_id,
            "target_hostname": run.target_hostname,
            "selected_modules": run.selected_modules,
        },
        created_at=now,
    )
    if commit_progress:
        db.commit()

    requests_started = 0
    scope_validations = 0

    def cancelled() -> bool:
        while True:
            db.expire_all()
            current_status = db.scalar(
                select(AssessmentRun.status).where(AssessmentRun.id == run_id)
            )
            if current_status in (
                AssessmentRunStatus.CANCELLING,
                AssessmentRunStatus.CANCELLED,
            ):
                return True
            if current_status == AssessmentRunStatus.PAUSED:
                time.sleep(0.1)
                continue
            return False

    def validate_scope(url: str, method: str) -> None:
        nonlocal requests_started, scope_validations
        if cancelled():
            raise AdapterExecutionError("cancelled", "The assessment was cancelled.")
        if requests_started >= http_policy.max_requests:
            raise AdapterExecutionError(
                "request_budget_exceeded",
                "Authorized live request budget was exceeded.",
            )
        current_run = db.scalar(select(AssessmentRun).where(AssessmentRun.id == run_id))
        if current_run is None or current_run.target_hostname != validated["hostname"]:
            raise AppError(
                code="scope_authorization_denied",
                message="The pinned target no longer matches the approved hostname.",
                status_code=409,
            )
        if current_run.deadline_at and current_run.deadline_at <= datetime.now(UTC):
            raise AdapterExecutionError(
                "execution_deadline_exceeded",
                "The authorized live execution deadline was exceeded.",
            )
        governance.revalidate_run(current_run)
        scope_validations += 1
        requests_started += 1
        _append_event(
            db,
            run=current_run,
            event_type="run.request.started",
            previous_status=current_run.status,
            payload={
                "request_count": requests_started,
                "method": method,
                "url": url[:512],
                "target_hostname": validated["hostname"],
            },
            created_at=datetime.now(UTC),
        )

    try:
        result = adapter.execute(
            target_url=http_policy.base_url,
            validate_scope=validate_scope,
            is_cancelled=cancelled,
            selected_modules=run.selected_modules,
            allowed_path_prefixes=http_policy.allowed_path_prefixes,
            excluded_paths=http_policy.excluded_paths,
            allowed_methods=http_policy.allowed_methods,
            allow_private_lab_hosts=http_policy.allow_private_lab_hosts,
            allowed_lab_identifiers=http_policy.allowed_lab_identifiers,
            max_requests=http_policy.max_requests,
            max_requests_per_sec=http_policy.max_requests_per_sec,
            request_timeout_seconds=http_policy.request_timeout_seconds,
            max_response_bytes=http_policy.max_response_bytes,
        )
        if (
            result.get("adapter_id") != AUTHORIZED_LIVE_ADAPTER_ID
            or result.get("execution_mode") != AUTHORIZED_LIVE_MODE
            or not isinstance(result.get("observations"), list)
            or not isinstance(result.get("checks"), dict)
        ):
            raise ValueError("Authorized live adapter returned an invalid result.")
        created_count, linked_count = _store_observations(db, run=run, result=result)
    except AdapterExecutionError as exc:
        if exc.code == "cancelled":
            return _finish_cancelled(
                db,
                run_id=run_id,
                attempt_number=attempt_number,
                request_count=requests_started,
                commit_progress=commit_progress,
                network_interaction=scope_validations > 0,
            )
        return _finish_failure(
            db,
            run=run,
            code=exc.code,
            now=datetime.now(UTC),
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=scope_validations > 0,
        )
    except AppError as exc:
        return _finish_failure(
            db,
            run=run,
            code=exc.code,
            now=datetime.now(UTC),
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=scope_validations > 0,
        )
    except ValueError:
        return _finish_failure(
            db,
            run=run,
            code="adapter_result_invalid",
            now=datetime.now(UTC),
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=scope_validations > 0,
        )

    if cancelled():
        return _finish_cancelled(
            db,
            run_id=run_id,
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=requests_started > 0,
        )

    db.expire_all()
    current_run = db.scalar(
        select(AssessmentRun).where(AssessmentRun.id == run_id).with_for_update()
    )
    if current_run is None:
        raise ValueError("Authorized live run disappeared before result persistence.")
    if current_run.status == AssessmentRunStatus.CANCELLING:
        return _finish_cancelled(
            db,
            run_id=run_id,
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=requests_started > 0,
        )

    completed_at = datetime.now(UTC)
    actual_requests = int(result.get("actual_requests_made") or 0)
    summary: dict[str, object] = {
        "status": "completed",
        "execution_mode": current_run.execution_mode,
        "adapter_id": result.get("adapter_id", AUTHORIZED_LIVE_ADAPTER_ID),
        "target_url": result.get("target_url"),
        "selected_modules": result.get("selected_modules"),
        "actual_requests_made": actual_requests,
        "successful_requests": result.get("successful_requests", 0),
        "failed_requests": result.get("failed_requests", 0),
        "skipped_requests": result.get("skipped_requests", 0),
        "requests_executed": result.get("requests_executed", []),
        "live_evidence_count": result.get("live_evidence_count", 0),
        "inferred_count": result.get("inferred_count", 0),
        "fixture_only_count": result.get("fixture_only_count", 0),
        "checks": result.get("checks", {}),
        "created_findings": created_count,
        "linked_findings": linked_count,
        "findings_created": created_count + linked_count,
        "network_interaction": actual_requests > 0,
        "observed_at": result.get("observed_at"),
        "completed_at": completed_at.isoformat(),
    }
    previous = current_run.status
    current_run.status = AssessmentRunStatus.COMPLETED
    current_run.completed_at = completed_at
    current_run.failure_code = None
    current_run.result_summary = summary
    current_run.revision += 1
    current_run.updated_at = completed_at
    _append_event(
        db,
        run=current_run,
        event_type="run.completed",
        previous_status=previous,
        payload={
            "attempt_number": attempt_number,
            "execution_mode": current_run.execution_mode,
            "result_summary": summary,
        },
        created_at=completed_at,
    )
    if commit_progress:
        db.commit()
    return summary
