from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.models.finding import Finding, FindingSeverity, RiskPriority
from app.models.security_intelligence import (
    FindingConfidence,
    FindingImportOrigin,
    FindingScoreAssessment,
)
from app.models.user import UserRole
from app.schemas.security_intelligence import (
    EvidenceImportRecord,
    FindingImportCreate,
    FindingImportRecord,
    FindingScoreCreate,
)
from app.services.controlled_local_run_executor import _store_observations
from app.services.cvss31 import calculate_cvss31_base_score, parse_cvss31_base_vector
from app.services.security_intelligence_service import (
    AUTOMATED_CALCULATOR_VERSION,
    MANUAL_CALCULATOR_VERSION,
    SecurityIntelligenceService,
    default_cvss31_vector_for_severity,
)


def test_cvss31_known_base_vector_and_canonical_order() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"

    canonical, score, severity = calculate_cvss31_base_score(vector)

    assert canonical == vector
    assert score == 9.8
    assert severity == "critical"


def test_cvss31_changed_scope_known_base_vector() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H"

    _, score, severity = calculate_cvss31_base_score(vector)

    assert score == 10.0
    assert severity == "critical"


def test_cvss31_known_high_vector() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H"

    _, score, severity = calculate_cvss31_base_score(vector)

    assert score == 8.8
    assert severity == "high"


@pytest.mark.parametrize(
    "vector",
    [
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H",
        "CVSS:3.1/AV:N/AV:L/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:Z",
        "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
    ],
)
def test_cvss31_rejects_incomplete_duplicate_invalid_and_wrong_version(vector: str) -> None:
    with pytest.raises(ValueError):
        parse_cvss31_base_vector(vector)


@pytest.mark.parametrize(
    ("severity", "expected_band"),
    [
        (FindingSeverity.INFO, "none"),
        (FindingSeverity.LOW, "low"),
        (FindingSeverity.MEDIUM, "medium"),
        (FindingSeverity.HIGH, "high"),
        (FindingSeverity.CRITICAL, "critical"),
    ],
)
def test_default_cvss31_vector_for_severity_is_valid(
    severity: FindingSeverity, expected_band: str
) -> None:
    vector = default_cvss31_vector_for_severity(severity)
    canonical, _, calculated_band = calculate_cvss31_base_score(vector)

    assert canonical == vector
    assert calculated_band == expected_band


def _make_mock_db(assessment: object, actor: object) -> tuple[MagicMock, list[object]]:
    added: list[object] = []
    findings_by_id: dict[object, Finding] = {}
    db = MagicMock()

    def _add(obj: object) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        added.append(obj)
        if isinstance(obj, Finding):
            findings_by_id[obj.id] = obj

    db.add.side_effect = _add
    db.get.side_effect = lambda model, key: (
        actor
        if getattr(model, "__name__", "") == "User"
        else findings_by_id.get(key)
    )
    # import_findings scalar calls per batch:
    # 1. assessment lookup -> assessment
    # 2. pre-check prior_source -> None (per record)
    # 3. loop prior_source -> None, existing_source -> None, existing_evidence -> None (per record)
    db.scalar.side_effect = [assessment, None, None, None, None, None, None, None, None, None]
    db.scalars.return_value.all.return_value = []
    return db, added


def test_automated_finding_score_persistence_and_confidence() -> None:
    workspace_id = uuid4()
    assessment_id = uuid4()
    target_id = uuid4()
    actor = SimpleNamespace(id=uuid4(), role=UserRole.ANALYST, email="analyst@example.com")
    assessment = SimpleNamespace(
        id=assessment_id,
        workspace_id=workspace_id,
        target_id=target_id,
        status="in_progress",
    )
    run = SimpleNamespace(
        id=uuid4(),
        workspace_id=workspace_id,
        assessment_id=assessment_id,
        execution_mode="controlled_local",
        authorization_id=None,
        created_by=actor.id,
    )
    db, added = _make_mock_db(assessment, actor)

    created, linked = _store_observations(
        db,
        run=run,
        result={
            "observations": [
                {
                    "source_record_id": "passive-header-1",
                    "title": "Missing CSP header",
                    "category": "security_configuration",
                    "severity": "info",
                    "affected_component": "/web/config",
                    "description": "Content-Security-Policy header was not set.",
                    "remediation_guidance": "Configure a strict Content-Security-Policy.",
                    "confidence": "tentative",
                    "confidence_basis": "Observed directly in controlled fixture response.",
                    "evidence_reference": "ev-header-1",
                    "evidence_description": "Missing Content-Security-Policy header.",
                },
                {
                    "source_record_id": "passive-cookie-1",
                    "title": "Cookie missing HttpOnly",
                    "category": "session_management",
                    "severity": "low",
                    "affected_component": "/web/login",
                    "description": "Session cookie lacks HttpOnly attribute.",
                    "remediation_guidance": "Set HttpOnly on session cookies.",
                    "cvss_vector": "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:N/A:N",
                    "confidence": "firm",
                    "confidence_basis": "Observed Set-Cookie metadata without HttpOnly.",
                    "evidence_reference": "ev-cookie-1",
                    "evidence_description": "Cookie metadata lacked HttpOnly.",
                },
            ]
        },
    )

    assert created == 2
    assert linked == 0

    scores = [obj for obj in added if isinstance(obj, FindingScoreAssessment)]
    findings = [obj for obj in added if isinstance(obj, Finding)]
    assert len(scores) == 2
    assert len(findings) == 2

    assert scores[0].calculator_version == AUTOMATED_CALCULATOR_VERSION
    assert scores[0].cvss_score == 0.0
    assert scores[0].cvss_severity == "none"
    assert scores[0].confidence == FindingConfidence.TENTATIVE
    assert scores[0].confidence_basis == "Observed directly in controlled fixture response."
    assert float(findings[0].risk_score) == 0.0
    assert findings[0].risk_priority == RiskPriority.P4

    assert scores[1].calculator_version == AUTOMATED_CALCULATOR_VERSION
    assert scores[1].vector == "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:N/A:N"
    assert scores[1].cvss_score == 3.1
    assert scores[1].cvss_severity == "low"
    assert scores[1].confidence == FindingConfidence.FIRM
    assert scores[1].confidence_basis == "Observed Set-Cookie metadata without HttpOnly."
    assert float(findings[1].risk_score) == 3.1
    assert findings[1].risk_priority == RiskPriority.P4


def test_calculator_version_distinguishes_automated_and_manual_scores() -> None:
    workspace_id = uuid4()
    assessment_id = uuid4()
    target_id = uuid4()
    actor = SimpleNamespace(id=uuid4(), role=UserRole.ADMIN, email="admin@example.com")
    assessment = SimpleNamespace(
        id=assessment_id,
        workspace_id=workspace_id,
        target_id=target_id,
        status="in_progress",
    )
    db, added = _make_mock_db(assessment, actor)
    service = SecurityIntelligenceService(db, workspace_id=workspace_id)

    service.import_findings(
        FindingImportCreate(
            assessment_id=assessment_id,
            origin=FindingImportOrigin.SYNTHETIC_FIXTURE,
            source_name="automated-scanner",
            records=[
                FindingImportRecord(
                    source_record_id="auto-1",
                    title="Automated medium finding",
                    category="headers",
                    severity=FindingSeverity.MEDIUM,
                    affected_component="/api",
                    description="Automated passive observation.",
                    remediation_guidance="Apply recommended header.",
                    cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:U/C:L/I:N/A:N",
                    confidence=FindingConfidence.FIRM,
                    confidence_basis="Automated passive check matched rule.",
                    evidence=[
                        EvidenceImportRecord(
                            evidence_reference="ev-auto-1",
                            evidence_type="configuration_note",
                            description="Automated evidence note.",
                        )
                    ],
                )
            ],
        ),
        actor=actor,
    )

    finding = next(obj for obj in added if isinstance(obj, Finding))
    db.scalar.side_effect = [finding, uuid4()]
    manual_score = service.create_score(
        finding.id,
        FindingScoreCreate(
            vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N",
            confidence=FindingConfidence.CONFIRMED,
            confidence_basis="Manually verified by security analyst.",
        ),
        actor=actor,
    )

    scores = [obj for obj in added if isinstance(obj, FindingScoreAssessment)]
    assert len(scores) == 2
    assert scores[0].calculator_version == AUTOMATED_CALCULATOR_VERSION
    assert scores[1].calculator_version == MANUAL_CALCULATOR_VERSION
    assert manual_score.calculator_version != scores[0].calculator_version
    assert float(finding.risk_score) == 7.5
    assert finding.risk_priority == RiskPriority.P2


def test_automated_observation_rejects_invalid_cvss_vector() -> None:
    workspace_id = uuid4()
    actor = SimpleNamespace(id=uuid4(), role=UserRole.ANALYST, email="analyst@example.com")
    run = SimpleNamespace(
        id=uuid4(),
        workspace_id=workspace_id,
        assessment_id=uuid4(),
        execution_mode="controlled_local",
        authorization_id=None,
        created_by=actor.id,
    )
    db, _ = _make_mock_db(SimpleNamespace(), actor)

    with pytest.raises(ValueError):
        _store_observations(
            db,
            run=run,
            result={
                "observations": [
                    {
                        "source_record_id": "bad-cvss-1",
                        "title": "Observation with invalid CVSS",
                        "category": "security_configuration",
                        "severity": "low",
                        "affected_component": "/web/config",
                        "description": "Invalid vector should be rejected.",
                        "remediation_guidance": "Fix vector.",
                        "cvss_vector": "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N",
                        "confidence": "firm",
                        "confidence_basis": "Invalid CVSS version test.",
                        "evidence_reference": "ev-bad-1",
                        "evidence_description": "Invalid CVSS vector test.",
                    }
                ]
            },
        )
