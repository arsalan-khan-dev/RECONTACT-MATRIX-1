"""Unit tests for fixture application, provenance, and replay behavior."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import AppError, ConflictError
from app.models.assessment import AssessmentStatus, AssessmentType
from app.models.finding import FindingOrigin, FindingStatus
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.finding_repository import FindingRepository
from app.schemas.synthetic_profiles import SyntheticProfileApplyRequest
from app.services.synthetic_profile_service import SyntheticProfileService


def _service_for(assessment: SimpleNamespace, monkeypatch: pytest.MonkeyPatch):
    persisted: dict[str, SimpleNamespace] = {}
    audit_events: list[dict[str, object]] = []
    actor = SimpleNamespace(id=uuid4())
    workspace_id = uuid4()

    def create_finding(_repository, **values):
        now = datetime.now(UTC)
        finding = SimpleNamespace(
            id=uuid4(),
            assessment_id=values["assessment_id"],
            target_id=values["target_id"],
            title=values["title"],
            category=values["category"],
            severity=values["severity"],
            status=FindingStatus.OPEN,
            risk_priority=values["risk_priority"],
            risk_score=values["risk_score"],
            origin=values["origin"],
            source_profile_id=values["source_profile_id"],
            source_fixture_id=values["source_fixture_id"],
            source_fixture_version=values["source_fixture_version"],
            affected_component=values["affected_component"],
            description=values["description"],
            remediation_guidance=values["remediation_guidance"],
            risk_rationale=None,
            reviewed_by=None,
            reviewed_at=None,
            created_by=values["created_by"],
            updated_by=None,
            created_at=now,
            updated_at=now,
        )
        persisted[finding.source_fixture_id] = finding
        return finding

    monkeypatch.setattr(
        AssessmentRepository,
        "get_by_id_for_update",
        lambda _repository, _assessment_id, *, workspace_id: assessment,
    )
    monkeypatch.setattr(
        FindingRepository,
        "list_profile_fixtures",
        lambda _repository, _assessment_id, _profile_id, fixture_ids, *, workspace_id: [
            persisted[fixture_id] for fixture_id in fixture_ids if fixture_id in persisted
        ],
    )
    monkeypatch.setattr(FindingRepository, "create", create_finding)

    class AuditStub:
        def record_event(self, **event):
            audit_events.append(event)

    service = SyntheticProfileService(
        db=object(),
        audit_service=AuditStub(),
        workspace_id=workspace_id,
    )
    return service, actor, persisted, audit_events


def test_profile_application_is_idempotent_and_records_fixture_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assessment = SimpleNamespace(
        id=uuid4(),
        target_id=uuid4(),
        status=AssessmentStatus.DRAFT,
        assessment_type=AssessmentType.WEB,
    )
    service, actor, persisted, audit_events = _service_for(assessment, monkeypatch)
    request = SyntheticProfileApplyRequest(profile_id="web-app-basics")

    first = service.apply_profile(assessment.id, request, actor)
    replay = service.apply_profile(assessment.id, request, actor)

    assert first.created_count == first.fixture_count == 3
    assert replay.created_count == 0
    assert {finding.id for finding in first.findings} == {
        finding.id for finding in replay.findings
    }
    assert len(persisted) == 3
    assert all(finding.origin == FindingOrigin.SYNTHETIC_FIXTURE for finding in first.findings)
    assert all(finding.source_profile_id == "web-app-basics" for finding in first.findings)
    assert all(finding.source_fixture_id for finding in first.findings)
    assert all(finding.source_fixture_version == "1.0" for finding in first.findings)
    assert all(finding.status == FindingStatus.OPEN for finding in first.findings)
    assert len(audit_events) == 2
    assert audit_events[-1]["actor"] == actor
    assert audit_events[-1]["metadata"]["created_count"] == 0


def test_profile_application_rejects_mismatched_assessments_and_fixture_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assessment = SimpleNamespace(
        id=uuid4(),
        target_id=uuid4(),
        status=AssessmentStatus.DRAFT,
        assessment_type=AssessmentType.API,
    )
    service, actor, persisted, _ = _service_for(assessment, monkeypatch)

    with pytest.raises(ConflictError, match="compatible with assessment types"):
        service.apply_profile(
            assessment.id,
            SyntheticProfileApplyRequest(profile_id="web-app-basics"),
            actor,
        )
    with pytest.raises(AppError, match="fixture IDs"):
        service.apply_profile(
            assessment.id,
            SyntheticProfileApplyRequest(
                profile_id="api-contract-basics",
                fixture_ids=["not-in-catalog"],
            ),
            actor,
        )
    assert not persisted
