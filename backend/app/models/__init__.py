"""SQLAlchemy ORM models."""

from sqlalchemy.orm import configure_mappers

from app.models.assessment import Assessment, AssessmentStatus, AssessmentType
from app.models.assessment_history import (
    AssessmentComparison,
    AssessmentFindingSnapshot,
    AssessmentSnapshot,
)
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApproval,
    RunApprovalDecision,
    RunEvent,
)
from app.models.audit_log import AuditLog, AuditOutcome
from app.models.bootstrap_state import BootstrapState
from app.models.finding import (
    Finding,
    FindingOrigin,
    FindingSeverity,
    FindingStatus,
    RiskPriority,
)
from app.models.finding_evidence import EvidenceType, FindingEvidence
from app.models.protocol_inventory import ProtocolInventoryImport
from app.models.reporting import ReportArtifact, ReportRecord
from app.models.run_dispatch import (
    RunDispatchAttempt,
    RunDispatchAttemptStatus,
    RunDispatchOutbox,
    RunDispatchRequestType,
    RunDispatchStatus,
)
from app.models.scope_policy import (
    ScanIntensity,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)
from app.models.security_intelligence import (
    AssessmentAuthorization,
    AuthorizationStatus,
    FindingConfidence,
    FindingImportBatch,
    FindingImportOrigin,
    FindingIntelligenceRun,
    FindingReviewItem,
    FindingScoreAssessment,
    FindingSource,
    IntelligenceRunStatus,
    OwnershipVerificationStatus,
    ReviewItemStatus,
    ReviewRecommendationType,
)
from app.models.synthetic_inventory import (
    ApiOperation,
    ApiOperationMethod,
    AssetImportBatch,
    DiscoveredAsset,
    InventoryAssetKind,
    InventoryDocumentFormat,
    InventoryOrigin,
    OpenApiImportBatch,
)
from app.models.target import Target, TargetStatus, TargetType
from app.models.target_credential import TargetCredential
from app.models.user import User, UserRole
from app.models.workspace import (
    Workspace,
    WorkspaceMembership,
    WorkspaceMembershipStatus,
    WorkspaceStatus,
)
from app.models.workspace_constraints import register_workspace_constraints

# Resolve ORM joins before adding database-only composite tenant constraints.
configure_mappers()
register_workspace_constraints()

__all__ = [
    "Assessment",
    "AssessmentRun",
    "AssessmentRunStatus",
    "RunApproval",
    "RunApprovalDecision",
    "RunEvent",
    "RunDispatchAttempt",
    "RunDispatchAttemptStatus",
    "RunDispatchOutbox",
    "RunDispatchRequestType",
    "RunDispatchStatus",
    "AssessmentStatus",
    "AssessmentType",
    "AuditLog",
    "AuditOutcome",
    "AssessmentAuthorization",
    "AuthorizationStatus",
    "EvidenceType",
    "Finding",
    "FindingConfidence",
    "FindingEvidence",
    "FindingImportBatch",
    "FindingImportOrigin",
    "FindingIntelligenceRun",
    "FindingOrigin",
    "FindingReviewItem",
    "FindingScoreAssessment",
    "FindingSource",
    "FindingSeverity",
    "FindingStatus",
    "IntelligenceRunStatus",
    "OwnershipVerificationStatus",
    "RiskPriority",
    "ReviewItemStatus",
    "ReviewRecommendationType",
    "ScanIntensity",
    "ScopeAuthorizationStatus",
    "ScopePolicy",
    "ScopePolicyStatus",
    "Target",
    "TargetCredential",
    "TargetStatus",
    "TargetType",
    "User",
    "UserRole",
    "AssessmentComparison",
    "AssessmentFindingSnapshot",
    "AssessmentSnapshot",
    "ReportArtifact",
    "ReportRecord",
    "BootstrapState",
    "ApiOperation",
    "ApiOperationMethod",
    "AssetImportBatch",
    "DiscoveredAsset",
    "InventoryAssetKind",
    "InventoryDocumentFormat",
    "InventoryOrigin",
    "OpenApiImportBatch",
    "ProtocolInventoryImport",
    "Workspace",
    "WorkspaceMembership",
    "WorkspaceMembershipStatus",
    "WorkspaceStatus",
]
