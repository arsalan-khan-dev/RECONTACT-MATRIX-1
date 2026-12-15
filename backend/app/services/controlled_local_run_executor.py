"""Persistence and governance boundary for the fixed controlled-local adapter."""

import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApprovalDecision,
    RunEvent,
)
from app.models.finding import Finding
from app.models.finding_evidence import EvidenceType, FindingEvidence
from app.models.security_intelligence import FindingImportOrigin, FindingSource
from app.models.user import User
from app.repositories.assessment_run_repository import AssessmentRunRepository
from app.schemas.security_intelligence import (
    EvidenceImportRecord,
    FindingImportCreate,
    FindingImportRecord,
)
from app.services.assessment_adapters import (
    LOCAL_ADAPTER,
    LOCAL_ADAPTER_ID,
    LOCAL_FIXTURE_ID,
    LOCAL_FIXTURE_PATHS,
    AdapterCancelled,
    AdapterExecutionError,
    ControlledLocalAdapter,
    validate_controlled_local_run_payload,
)
from app.services.assessment_run_service import AssessmentRunService
from app.services.evidence_service import compute_canonical_integrity_hash
from app.services.security_intelligence_service import (
    SecurityIntelligenceService,
    default_cvss31_vector_for_severity,
)

LOCAL_EXECUTION_MAX_SECONDS = 30


def _append_event(
    db: Session,
    *,
    run: AssessmentRun,
    event_type: str,
    previous_status: AssessmentRunStatus,
    payload: dict[str, object],
    created_at: datetime,
) -> None:
    sequence = (
        int(
            db.scalar(
                select(func.coalesce(func.max(RunEvent.sequence_no), 0)).where(
                    RunEvent.run_id == run.id
                )
            )
            or 0
        )
        + 1
    )
    db.add(
        RunEvent(
            workspace_id=run.workspace_id,
            run_id=run.id,
            sequence_no=sequence,
            event_type=event_type,
            previous_status=previous_status,
            new_status=run.status,
            actor_id=None,
            correlation_id=run.correlation_id,
            payload=payload,
            created_at=created_at,
        )
    )
    db.flush()


def _approval_is_current(run: AssessmentRun, db: Session, now: datetime) -> bool:
    approval = AssessmentRunRepository(db).get_latest_approval(run.id)
    return bool(
        approval is not None
        and approval.decision == RunApprovalDecision.APPROVED
        and approval.reviewer_id is not None
        and approval.reviewer_id not in (run.created_by, run.submitted_by)
        and approval.plan_hash == run.plan_hash
        and approval.scope_policy_id == run.scope_policy_id
        and approval.scope_policy_version == run.scope_policy_version
        and approval.authorization_id == run.authorization_id
        and approval.target_hostname == run.target_hostname
        and approval.execution_mode == run.execution_mode
        and approval.adapter_id == run.adapter_id
        and approval.profile_id == run.profile_id
        and approval.profile_version == run.profile_version
        and run.approved_by == approval.reviewer_id
        and approval.valid_until.astimezone(UTC) > now
    )


def _store_observations(
    db: Session,
    *,
    run: AssessmentRun,
    result: dict[str, object],
) -> tuple[int, int]:
    if run.execution_mode == "controlled_local":
        source_name = "controlled-local-fixture-v1"
        evidence_type = EvidenceType.CONFIGURATION_NOTE
        origin = FindingImportOrigin.SYNTHETIC_FIXTURE
        authorization_id = None
    elif run.execution_mode == "authorized_config":
        source_name = "authorized-https-configuration-v1"
        evidence_type = EvidenceType.HEADER_SNAPSHOT
        origin = FindingImportOrigin.AUTHORIZED_IMPORT
        authorization_id = run.authorization_id
        if authorization_id is None:
            raise ValueError("Authorized configuration results require a pinned authorization.")
    else:
        raise ValueError("Unsupported execution mode for observation persistence.")
    observations = result.get("observations")
    if not isinstance(observations, list):
        raise ValueError("Controlled-local adapter returned an invalid observation collection.")
    if not observations:
        return 0, 0
    actor = db.get(User, run.created_by)
    if actor is None:
        raise ValueError("Run creator is unavailable for result provenance.")

    records: list[FindingImportRecord] = []
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("Controlled-local adapter returned an invalid observation.")
        evidence = EvidenceImportRecord(
            evidence_reference=str(item["evidence_reference"]),
            evidence_type=evidence_type,
            description=str(item["evidence_description"]),
            check_id=str(item["check_id"]) if item.get("check_id") else None,
            check_version=str(item["check_version"]) if item.get("check_version") else None,
            affected_url=(
                str(item["affected_component"]) if item.get("affected_component") else None
            ),
            observed_at=(
                datetime.fromisoformat(str(item["observed_at"]).replace("Z", "+00:00"))
                if item.get("observed_at")
                else None
            ),
        )
        raw_cvss_vector = item.get("cvss_vector")
        severity_str = str(item["severity"])
        if raw_cvss_vector is not None:
            cvss_vector: str | None = str(raw_cvss_vector)
        elif severity_str.lower() != "info":
            cvss_vector = default_cvss31_vector_for_severity(severity_str)
        else:
            cvss_vector = None
        records.append(
            FindingImportRecord(
                source_record_id=str(item["source_record_id"]),
                title=str(item["title"]),
                category=str(item["category"]),
                severity=severity_str,
                affected_component=str(item["affected_component"]),
                check_id=str(item["check_id"]) if item.get("check_id") else None,
                check_version=str(item["check_version"]) if item.get("check_version") else None,
                affected_url=(
                    str(item["affected_component"]) if item.get("affected_component") else None
                ),
                observed_at=(
                    datetime.fromisoformat(str(item["observed_at"]).replace("Z", "+00:00"))
                    if item.get("observed_at")
                    else None
                ),
                description=str(item["description"]),
                remediation_guidance=str(item["remediation_guidance"]),
                cvss_vector=cvss_vector,
                confidence=str(item["confidence"]),
                confidence_basis=str(item["confidence_basis"]),
                evidence=[evidence],
            )
        )

    batch = SecurityIntelligenceService(
        db,
        workspace_id=run.workspace_id,
    ).import_findings(
        FindingImportCreate(
            assessment_id=run.assessment_id,
            origin=origin,
            source_name=source_name,
            authorization_id=authorization_id,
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
            raise ValueError("Controlled-local source points to a missing finding.")
        finding.execution_mode = run.execution_mode
        evidence_items = list(
            db.scalars(
                select(FindingEvidence).where(FindingEvidence.finding_id == finding.id)
            ).all()
        )
        for evidence_item in evidence_items:
            evidence_item.execution_mode = run.execution_mode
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


def execute_controlled_local_run(
    db: Session,
    payload: object,
    *,
    adapter: ControlledLocalAdapter = LOCAL_ADAPTER,
    commit_progress: bool = True,
) -> dict[str, object]:
    validated = validate_controlled_local_run_payload(payload)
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
        raise ValueError("Controlled-local run was not found.")
    if (
        run.execution_mode != "controlled_local"
        or run.adapter_id != LOCAL_ADAPTER_ID
        or run.local_fixture_id != LOCAL_FIXTURE_ID
        or run.plan_hash != validated["plan_hash"]
        or run.correlation_id != validated["correlation_id"]
    ):
        raise ValueError("Controlled-local dispatch payload does not match the stored run.")
    if run.status in (
        AssessmentRunStatus.COMPLETED,
        AssessmentRunStatus.FAILED,
        AssessmentRunStatus.CANCELLED,
    ):
        if run.result_summary is None:
            raise ValueError("Terminal controlled-local run has no result summary.")
        return run.result_summary
    if run.status != AssessmentRunStatus.QUEUED:
        raise ValueError("Controlled-local run is not queued.")

    now = datetime.now(UTC)
    if not _approval_is_current(run, db, now):
        return _finish_failure(
            db,
            run=run,
            code="scope_authorization_denied",
            now=now,
            attempt_number=int(validated["attempt_number"]),
            request_count=0,
            commit_progress=commit_progress,
        )
    try:
        AssessmentRunService(db, workspace_id=run.workspace_id).revalidate_run(run)
    except AppError as exc:
        return _finish_failure(
            db,
            run=run,
            code=exc.code,
            now=now,
            attempt_number=int(validated["attempt_number"]),
            request_count=0,
            commit_progress=commit_progress,
        )

    previous = run.status
    run.status = AssessmentRunStatus.RUNNING
    run.started_at = run.started_at or now
    run.current_attempt = int(validated["attempt_number"])
    run.deadline_at = now + timedelta(seconds=LOCAL_EXECUTION_MAX_SECONDS)
    _append_event(
        db,
        run=run,
        event_type="run.started",
        previous_status=previous,
        payload={
            "attempt_number": run.current_attempt,
            "execution_mode": run.execution_mode,
            "adapter_id": run.adapter_id,
            "fixture_id": run.local_fixture_id,
        },
        created_at=now,
    )
    if commit_progress:
        db.commit()

    governance = AssessmentRunService(db, workspace_id=run.workspace_id)
    requests_started = 0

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
                current_run = db.scalar(
                    select(AssessmentRun).where(AssessmentRun.id == run_id)
                )
                if (
                    current_run is not None
                    and current_run.deadline_at
                    and current_run.deadline_at <= datetime.now(UTC)
                ):
                    return True
                time.sleep(0.1)
                continue
            return False

    def validate_path(path: str) -> None:
        nonlocal requests_started
        if path not in LOCAL_FIXTURE_PATHS:
            raise AppError(
                code="scope_authorization_denied",
                message="Controlled-local request path is not allowlisted.",
                status_code=403,
            )
        if cancelled():
            raise AdapterCancelled()
        current_run = db.scalar(
            select(AssessmentRun).where(AssessmentRun.id == run_id).with_for_update()
        )
        if current_run is None:
            raise AppError(
                code="scope_authorization_denied",
                message="Controlled-local run no longer exists.",
                status_code=409,
            )
        if current_run.deadline_at and current_run.deadline_at <= datetime.now(UTC):
            raise AdapterExecutionError(
                "execution_deadline_exceeded",
                "The controlled-local execution deadline was exceeded.",
            )
        governance.revalidate_run(current_run)
        if commit_progress:
            db.commit()
        requests_started += 1

    try:
        result = adapter.execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=validate_path,
            is_cancelled=cancelled,
        )
        if cancelled():
            raise AdapterCancelled()
        created_count, linked_count = _store_observations(db, run=run, result=result)
    except AdapterCancelled:
        return _finish_cancelled(
            db,
            run_id=run_id,
            attempt_number=int(validated["attempt_number"]),
            request_count=requests_started,
            commit_progress=commit_progress,
        )
    except (AdapterExecutionError, AppError) as exc:
        return _finish_failure(
            db,
            run=run,
            code=exc.code,
            now=datetime.now(UTC),
            attempt_number=int(validated["attempt_number"]),
            request_count=requests_started,
            commit_progress=commit_progress,
        )
    except ValueError:
        return _finish_failure(
            db,
            run=run,
            code="adapter_result_invalid",
            now=datetime.now(UTC),
            attempt_number=int(validated["attempt_number"]),
            request_count=requests_started,
            commit_progress=commit_progress,
        )

    db.expire_all()
    current_run = db.scalar(
        select(AssessmentRun).where(AssessmentRun.id == run_id).with_for_update()
    )
    if current_run is None:
        raise ValueError("Controlled-local run disappeared before result persistence.")
    if current_run.status == AssessmentRunStatus.CANCELLING:
        return _finish_cancelled(
            db,
            run_id=run_id,
            attempt_number=int(validated["attempt_number"]),
            request_count=requests_started,
            commit_progress=commit_progress,
        )

    completed_at = datetime.now(UTC)
    summary = {
        **result,
        "status": "completed",
        "created_findings": created_count,
        "linked_findings": linked_count,
        "findings_created": created_count + linked_count,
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
            "attempt_number": int(validated["attempt_number"]),
            "execution_mode": current_run.execution_mode,
            "result_summary": summary,
        },
        created_at=completed_at,
    )
    if commit_progress:
        db.commit()
    return summary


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
    summary = {
        "status": "failed",
        "execution_mode": run.execution_mode,
        "adapter_id": run.adapter_id,
        "provenance": (
            "controlled_local_fixture"
            if run.execution_mode == "controlled_local"
            else "authorized_https_configuration"
        ),
        "request_count": request_count,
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
        raise ValueError("Controlled-local run disappeared during cancellation.")
    if run.status == AssessmentRunStatus.CANCELLED and run.result_summary is not None:
        return run.result_summary
    now = datetime.now(UTC)
    previous = run.status
    run.status = AssessmentRunStatus.CANCELLED
    run.cancelled_at = now
    run.completed_at = now
    run.current_attempt = attempt_number
    summary = {
        "status": "cancelled",
        "execution_mode": run.execution_mode,
        "adapter_id": run.adapter_id,
        "provenance": (
            "controlled_local_fixture"
            if run.execution_mode == "controlled_local"
            else "authorized_https_configuration"
        ),
        "request_count": request_count,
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
