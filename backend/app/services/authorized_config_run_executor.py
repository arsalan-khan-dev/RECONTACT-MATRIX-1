"""Persistence and governance boundary for authorized HTTPS homepage inspections."""

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment_run import AssessmentRun, AssessmentRunStatus, RunEvent
from app.services.assessment_adapters import AdapterExecutionError
from app.services.assessment_run_service import AssessmentRunService
from app.services.authorized_config_adapter import AuthorizedConfigAdapter
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_ADAPTER_ID,
    validate_authorized_config_run_payload,
)
from app.services.controlled_local_run_executor import (
    _append_event,
    _approval_is_current,
    _finish_cancelled,
    _finish_failure,
    _store_observations,
)

AUTHORIZED_CONFIG_MAX_SECONDS = 10
_ADAPTER = AuthorizedConfigAdapter()
_HEADER_LABELS = {
    "content-security-policy": "Content-Security-Policy",
    "strict-transport-security": "Strict-Transport-Security",
    "referrer-policy": "Referrer-Policy",
    "x-content-type-options": "X-Content-Type-Options",
    "x-frame-options": "X-Frame-Options",
    "permissions-policy": "Permissions-Policy",
}


def _finding_observations(
    result: dict[str, object],
    hostname: str,
    run_id: UUID,
) -> list[dict[str, object]]:
    raw = result.get("observations")
    if not isinstance(raw, dict):
        raise ValueError("Authorized configuration adapter returned invalid observations.")
    status = raw.get("status")
    certificate = raw.get("tls_certificate")
    headers = raw.get("headers")
    cookies = raw.get("cookies")
    observed_at = result.get("observed_at")
    if (
        not isinstance(status, dict)
        or not isinstance(status.get("code"), int)
        or isinstance(status.get("code"), bool)
        or not isinstance(certificate, dict)
        or certificate.get("valid") is not True
        or certificate.get("hostname_match") is not True
        or not isinstance(certificate.get("not_before"), str)
        or not isinstance(certificate.get("not_after"), str)
        or not isinstance(headers, dict)
        or not isinstance(cookies, list)
        or not isinstance(observed_at, str)
    ):
        raise ValueError("Authorized configuration adapter returned invalid observations.")
    if any(
        not isinstance(value, dict) or not isinstance(value.get("present"), bool)
        for value in headers.values()
    ):
        raise ValueError("Authorized configuration adapter returned invalid header metadata.")
    if any(
        not isinstance(cookie, dict)
        or not isinstance(cookie.get("secure"), bool)
        or not isinstance(cookie.get("httponly"), bool)
        or cookie.get("samesite") not in (None, "strict", "lax", "none")
        for cookie in cookies
    ):
        raise ValueError("Authorized configuration adapter returned invalid cookie metadata.")

    host_key = sha256(f"{run_id}:{hostname}".encode("ascii")).hexdigest()[:12]
    snapshot = {
        "hostname": hostname,
        "observed_at": observed_at,
        "http_status": status["code"],
        "tls_certificate": {
            "valid": True,
            "hostname_match": True,
            "not_before": certificate.get("not_before"),
            "not_after": certificate.get("not_after"),
        },
        "security_headers": headers,
        "cookie_security_attributes": {
            "observed_count": len(cookies),
            "missing_secure_count": sum(not cookie["secure"] for cookie in cookies),
            "missing_httponly_count": sum(not cookie["httponly"] for cookie in cookies),
            "missing_samesite_count": sum(cookie["samesite"] is None for cookie in cookies),
        },
    }
    snapshot_text = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    records: list[dict[str, object]] = []

    def add_record(
        *,
        key: str,
        title: str,
        category: str,
        severity: str,
        confidence: str,
        description: str,
        recommendation: str,
    ) -> None:
        source_id = f"https-config-{host_key}-{key}"
        records.append(
            {
                "source_record_id": source_id,
                "title": title,
                "category": category,
                "severity": severity,
                "affected_component": hostname,
                "description": description,
                "remediation_guidance": recommendation,
                "confidence": confidence,
                "confidence_basis": (
                    "This record reflects only the single, approved HTTPS homepage response; "
                    "it does not establish exploitability or application-wide configuration."
                ),
                "evidence_reference": f"ac-{host_key}-{key}",
                "evidence_description": snapshot_text,
            }
        )

    add_record(
        key="snapshot",
        title="HTTPS homepage configuration observed",
        category="confirmed_configuration_observation",
        severity="info",
        confidence="confirmed",
        description=(
            f"The approved HTTPS homepage returned status {status['code']}. A verified TLS "
            "certificate and selected security-header and cookie-attribute metadata were "
            f"observed at {observed_at}. Header values and cookie contents were not retained."
        ),
        recommendation=(
            "Compare this bounded configuration snapshot with documented application "
            "requirements; it is not a vulnerability determination."
        ),
    )

    for key in ("content-security-policy", "strict-transport-security"):
        item = headers.get(key)
        if isinstance(item, dict) and item.get("present") is False:
            label = _HEADER_LABELS[key]
            add_record(
                key=key.replace("-", ""),
                title=f"{label} was not observed on the approved homepage",
                category="potential_configuration_concern",
                severity="info",
                confidence="tentative",
                description=(
                    f"{label} was not observed in the single homepage response. Its absence "
                    "may be intentional and does not by itself establish a vulnerability."
                ),
                recommendation=(
                    f"Review whether {label} is appropriate for this application and configure "
                    "it only in accordance with its deployment requirements."
                ),
            )

    if cookies and any(not cookie["secure"] for cookie in cookies):
        add_record(
            key="cookieSecure",
            title="A homepage cookie lacked the Secure attribute",
            category="potential_configuration_concern",
            severity="info",
            confidence="tentative",
            description=(
                "At least one Set-Cookie response lacked the Secure attribute. Cookie names, "
                "values, and other personal response data were not retained."
            ),
            recommendation=(
                "Review each cookie's purpose and set Secure where the cookie is intended to "
                "be sent only over HTTPS."
            ),
        )
    if cookies and any(not cookie["httponly"] for cookie in cookies):
        add_record(
            key="cookieHttpOnly",
            title="A homepage cookie lacked the HttpOnly attribute",
            category="potential_configuration_concern",
            severity="info",
            confidence="tentative",
            description=(
                "At least one Set-Cookie response lacked the HttpOnly attribute. Cookie names "
                "and values were not retained; this observation does not establish a flaw."
            ),
            recommendation=(
                "Review whether each cookie requires client-side access and set HttpOnly when "
                "application behavior permits."
            ),
        )
    if cookies and any(cookie["samesite"] is None for cookie in cookies):
        add_record(
            key="cookieSameSite",
            title="A homepage cookie lacked a recognized SameSite attribute",
            category="potential_configuration_concern",
            severity="info",
            confidence="tentative",
            description=(
                "At least one Set-Cookie response had no recognized SameSite value. Cookie "
                "names and values were not retained."
            ),
            recommendation=(
                "Review cross-site cookie requirements and set an appropriate SameSite policy."
            ),
        )
    return records


def execute_authorized_config_run(
    db: Session,
    payload: object,
    *,
    adapter: AuthorizedConfigAdapter = _ADAPTER,
    commit_progress: bool = True,
) -> dict[str, object]:
    validated = validate_authorized_config_run_payload(payload)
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
        raise ValueError("Authorized configuration run was not found.")
    if (
        run.execution_mode != "authorized_config"
        or run.adapter_id != AUTHORIZED_CONFIG_ADAPTER_ID
        or run.target_hostname != validated["hostname"]
        or run.plan_hash != validated["plan_hash"]
        or run.correlation_id != validated["correlation_id"]
    ):
        raise ValueError("Authorized configuration dispatch payload does not match the stored run.")
    if run.status in (
        AssessmentRunStatus.COMPLETED,
        AssessmentRunStatus.FAILED,
        AssessmentRunStatus.CANCELLED,
    ):
        if run.result_summary is None:
            raise ValueError("Terminal authorized configuration run has no result summary.")
        return run.result_summary
    if run.status != AssessmentRunStatus.QUEUED:
        raise ValueError("Authorized configuration run is not queued.")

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
        governance.revalidate_run(run)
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

    previous = run.status
    run.status = AssessmentRunStatus.RUNNING
    run.started_at = run.started_at or now
    run.current_attempt = attempt_number
    run.deadline_at = now + timedelta(seconds=AUTHORIZED_CONFIG_MAX_SECONDS)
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

    def validate_scope() -> None:
        nonlocal requests_started, scope_validations
        if cancelled():
            raise AdapterExecutionError("cancelled", "The assessment was cancelled.")
        if requests_started >= 1:
            raise AdapterExecutionError(
                "request_budget_exceeded",
                "Authorized configuration runs are limited to one homepage request.",
            )
        current_run = db.scalar(
            select(AssessmentRun).where(AssessmentRun.id == run_id)
        )
        if current_run is None or current_run.target_hostname != validated["hostname"]:
            raise AppError(
                code="scope_authorization_denied",
                message="The pinned target no longer matches the approved hostname.",
                status_code=409,
            )
        if current_run.deadline_at and current_run.deadline_at <= datetime.now(UTC):
            raise AdapterExecutionError(
                "execution_deadline_exceeded",
                "The authorized configuration execution deadline was exceeded.",
            )
        _target, current_policy, _authorization = governance.revalidate_run(current_run)
        scope_validations += 1
        if scope_validations == 1:
            return
        if scope_validations != 2:
            raise AdapterExecutionError(
                "request_budget_exceeded",
                "Authorized configuration runs are limited to one homepage request.",
            )
        target_lock_key = int.from_bytes(
            sha256(str(validated["hostname"]).encode("ascii")).digest()[:8],
            byteorder="big",
            signed=True,
        )
        lock_acquired = db.scalar(select(func.pg_try_advisory_xact_lock(target_lock_key)))
        if lock_acquired is not True:
            raise AdapterExecutionError(
                "target_concurrency_limit",
                "Another authorized configuration request is active for this hostname.",
            )
        last_request = db.scalar(
            select(func.max(RunEvent.created_at))
            .join(AssessmentRun, RunEvent.run_id == AssessmentRun.id)
            .where(
                AssessmentRun.execution_mode == "authorized_config",
                AssessmentRun.target_hostname == validated["hostname"],
                RunEvent.event_type == "run.request.started",
            )
        )
        minimum_interval = timedelta(seconds=1 / current_policy.max_requests_per_sec)
        request_started_at = datetime.now(UTC)
        if (
            last_request is not None
            and request_started_at - last_request.astimezone(UTC) < minimum_interval
        ):
            raise AdapterExecutionError(
                "request_rate_limited",
                "The approved scope request-rate limit has not elapsed.",
            )
        _append_event(
            db,
            run=current_run,
            event_type="run.request.started",
            previous_status=current_run.status,
            payload={
                "request_count": 1,
                "target_hostname": validated["hostname"],
            },
            created_at=request_started_at,
        )
        requests_started += 1

    try:
        result = asyncio.run(
            adapter.execute(
                hostname=str(validated["hostname"]),
                validate_scope=validate_scope,
                is_cancelled=cancelled,
            )
        )
        if (
            result.get("adapter_id") != AUTHORIZED_CONFIG_ADAPTER_ID
            or result.get("provenance") != "passive_https_configuration"
            or result.get("hostname") != validated["hostname"]
            or not isinstance(result.get("request_count"), int)
            or isinstance(result.get("request_count"), bool)
            or result.get("request_count") != requests_started
            or result.get("network_interaction") is not True
        ):
            raise ValueError("Authorized configuration adapter returned an invalid result.")
        stored_result = {
            **result,
            "observations": _finding_observations(
                result,
                str(run.target_hostname),
                run.id,
            ),
        }
        created_count, linked_count = _store_observations(db, run=run, result=stored_result)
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
            network_interaction=True,
        )
    db.expire_all()
    current_run = db.scalar(
        select(AssessmentRun).where(AssessmentRun.id == run_id).with_for_update()
    )
    if current_run is None:
        raise ValueError("Authorized configuration run disappeared before result persistence.")
    if current_run.status == AssessmentRunStatus.CANCELLING:
        return _finish_cancelled(
            db,
            run_id=run_id,
            attempt_number=attempt_number,
            request_count=requests_started,
            commit_progress=commit_progress,
            network_interaction=True,
        )

    completed_at = datetime.now(UTC)
    summary = {
        **result,
        "status": "completed",
        "created_findings": created_count,
        "linked_findings": linked_count,
        "findings_created": created_count + linked_count,
        "unverified_properties": [
            "Only the exact approved HTTPS homepage was inspected.",
            "No crawling, authentication, API probing, or state-changing requests were performed.",
            "Observed configuration does not establish exploitability or application-wide posture.",
        ],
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
