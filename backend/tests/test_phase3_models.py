"""PostgreSQL model and constraint tests for Phase 3 Milestone 1."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Assessment,
    AssessmentStatus,
    AssessmentType,
    EvidenceType,
    Finding,
    FindingEvidence,
    FindingSeverity,
    FindingStatus,
    RiskPriority,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
    Target,
    TargetStatus,
    TargetType,
    User,
    UserRole,
)


def _seed_target_and_policy(db: Session) -> tuple[User, Target, ScopePolicy]:
    user = User(
        email=f"p3m1-{uuid4().hex[:8]}@recontact.dev",
        full_name="Phase3 M1 Tester",
        hashed_password=hash_password("StrongPass123"),
        role=UserRole.ADMIN,
    )
    db.add(user)
    db.flush()

    target = Target(
        name=f"P3-Lab-{uuid4().hex[:8]}",
        target_type=TargetType.HYBRID,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-P3",
        authorization_confirmed=True,
        status=TargetStatus.ACTIVE,
        created_by=user.id,
    )
    db.add(target)
    db.flush()

    policy = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=["juice-shop:3000"],
        allowed_path_prefixes=["/rest"],
        excluded_paths=[],
        max_requests_per_sec=2,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        policy_status=ScopePolicyStatus.ACTIVE,
        expires_at=datetime.now(UTC) + timedelta(days=7),
        created_by=user.id,
    )
    db.add(policy)
    db.flush()
    return user, target, policy


def test_assessment_finding_evidence_relationships_and_defaults(pg_session: Session) -> None:
    """Models construct cleanly with UUIDs, UTC timestamps, defaults, and relationships."""
    user, target, policy = _seed_target_and_policy(pg_session)

    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name="Synthetic Governance Assessment #1",
        description="Inert record-management assessment",
        assessment_type=AssessmentType.API,
        created_by=user.id,
    )
    pg_session.add(assessment)
    pg_session.flush()

    assert assessment.id is not None
    assert assessment.status == AssessmentStatus.DRAFT
    assert assessment.created_at.tzinfo is not None
    assert assessment.target.id == target.id
    assert assessment.scope_policy.id == policy.id

    finding = Finding(
        assessment_id=assessment.id,
        target_id=target.id,
        title="Synthetic Missing Auth Check",
        category="API2:Broken Authentication",
        severity=FindingSeverity.HIGH,
        risk_priority=RiskPriority.P2,
        risk_score=Decimal("7.5"),
        affected_component="/rest/synthetic/profile",
        description="Synthetic observation describing missing auth requirement.",
        remediation_guidance="Enforce authentication middleware on endpoint.",
        created_by=user.id,
    )
    pg_session.add(finding)
    pg_session.flush()

    assert finding.status == FindingStatus.OPEN
    assert finding.risk_score == Decimal("7.5")
    assert finding.assessment.id == assessment.id

    ev = FindingEvidence(
        finding_id=finding.id,
        evidence_reference="SYNTH-EV-001",
        evidence_type=EvidenceType.SYNTHETIC_OBSERVATION,
        description="Sanitized synthetic observation note.",
        provenance="synthetic_fixture",
        integrity_hash="a" * 64,
        created_by=user.id,
    )
    pg_session.add(ev)
    pg_session.flush()

    assert ev.id is not None
    assert ev.finding.id == finding.id
    pg_session.refresh(assessment)
    assert len(assessment.findings) == 1
    pg_session.refresh(finding)
    assert len(finding.evidence_items) == 1


def test_finding_risk_score_bounds_and_evidence_uniqueness(pg_session: Session) -> None:
    """Database rejects out-of-range risk_score and duplicate evidence_reference."""
    user, target, policy = _seed_target_and_policy(pg_session)

    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name="Constraint Check Assessment",
        assessment_type=AssessmentType.WEB,
        created_by=user.id,
    )
    pg_session.add(assessment)
    pg_session.flush()

    # Out-of-bounds risk_score (> 10.0)
    bad_high = Finding(
        assessment_id=assessment.id,
        target_id=target.id,
        title="Bad High Score",
        category="Config",
        severity=FindingSeverity.LOW,
        risk_score=Decimal("10.1"),
        affected_component="/",
        description="Synthetic",
        remediation_guidance="Synthetic",
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(bad_high)
        pg_session.flush()

    # Out-of-bounds risk_score (< 0.0)
    bad_neg = Finding(
        assessment_id=assessment.id,
        target_id=target.id,
        title="Bad Negative Score",
        category="Config",
        severity=FindingSeverity.INFO,
        risk_score=Decimal("-0.1"),
        affected_component="/",
        description="Synthetic",
        remediation_guidance="Synthetic",
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(bad_neg)
        pg_session.flush()

    # Valid finding + duplicate evidence reference check
    good_finding = Finding(
        assessment_id=assessment.id,
        target_id=target.id,
        title="Valid Boundary Finding",
        category="Config",
        severity=FindingSeverity.MEDIUM,
        risk_score=Decimal("0.0"),
        affected_component="/api/health",
        description="Synthetic",
        remediation_guidance="Synthetic",
        created_by=user.id,
    )
    pg_session.add(good_finding)
    pg_session.flush()

    ev1 = FindingEvidence(
        finding_id=good_finding.id,
        evidence_reference="SYNTH-DUP-1",
        evidence_type=EvidenceType.CONFIGURATION_NOTE,
        description="First note",
        provenance="synthetic_fixture",
        created_by=user.id,
    )
    pg_session.add(ev1)
    pg_session.flush()

    ev_dup = FindingEvidence(
        finding_id=good_finding.id,
        evidence_reference="SYNTH-DUP-1",
        evidence_type=EvidenceType.CONFIGURATION_NOTE,
        description="Duplicate ref",
        provenance="synthetic_fixture",
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(ev_dup)
        pg_session.flush()
