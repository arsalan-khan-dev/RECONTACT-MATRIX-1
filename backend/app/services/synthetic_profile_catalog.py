"""Static catalog of safe, non-operational synthetic assessment fixtures."""

from app.models.assessment import AssessmentType
from app.schemas.synthetic_profiles import (
    SyntheticAssessmentProfile,
    SyntheticFindingFixture,
    SyntheticProfileCatalogRead,
)

CATALOG_VERSION = "1.0"

PROFILES: tuple[SyntheticAssessmentProfile, ...] = (
    SyntheticAssessmentProfile(
        profile_id="web-app-basics",
        name="Web application basics",
        description=(
            "Illustrative web application finding records for UI, workflow, and reporting tests. "
            "These fixtures are not observations about a real target."
        ),
        version="1.0",
        compatible_assessment_types=(AssessmentType.WEB, AssessmentType.HYBRID),
        fixtures=(
            SyntheticFindingFixture(
                fixture_id="web-access-review",
                title="Role-specific access review needed",
                category="Authorization",
                severity="high",
                risk_priority="p1",
                risk_score=8.0,
                affected_component="synthetic-document-area",
                description=(
                    "Synthetic scenario: the example application has not documented how "
                    "role-specific access is reviewed. No target was contacted and no access "
                    "control was tested."
                ),
                remediation_guidance=(
                    "Document intended roles and review access decisions using approved "
                    "development records."
                ),
            ),
            SyntheticFindingFixture(
                fixture_id="web-session-policy",
                title="Session policy documentation is incomplete",
                category="Session Management",
                severity="medium",
                risk_priority="p2",
                risk_score=5.4,
                affected_component="synthetic-session-policy",
                description=(
                    "Synthetic scenario: example session lifetime and renewal requirements are "
                    "not recorded in the sample design."
                ),
                remediation_guidance=(
                    "Define and document session lifetime, renewal, and termination expectations "
                    "for the example application."
                ),
            ),
            SyntheticFindingFixture(
                fixture_id="web-error-handling",
                title="User-facing error behavior needs a documented standard",
                category="Error Handling",
                severity="low",
                risk_priority="p3",
                risk_score=2.8,
                affected_component="synthetic-error-page",
                description=(
                    "Synthetic scenario: the sample design does not specify consistent "
                    "user-facing error messages."
                ),
                remediation_guidance=(
                    "Specify generic user-facing errors and retain diagnostic details only in "
                    "approved internal development records."
                ),
            ),
        ),
    ),
    SyntheticAssessmentProfile(
        profile_id="api-contract-basics",
        name="API contract basics",
        description=(
            "Illustrative API governance finding records for contract and review workflow tests. "
            "No API calls or schema discovery are performed."
        ),
        version="1.0",
        compatible_assessment_types=(AssessmentType.API, AssessmentType.HYBRID),
        fixtures=(
            SyntheticFindingFixture(
                fixture_id="api-role-contract",
                title="API role expectations need review",
                category="Authorization",
                severity="high",
                risk_priority="p1",
                risk_score=7.8,
                affected_component="synthetic-api-operation",
                description=(
                    "Synthetic scenario: the example API contract does not describe the roles "
                    "expected for each operation. This is not a test result."
                ),
                remediation_guidance=(
                    "Document intended role requirements in the approved API contract and review "
                    "them with the service owner."
                ),
            ),
            SyntheticFindingFixture(
                fixture_id="api-validation-contract",
                title="Input validation expectations are not recorded",
                category="Input Validation",
                severity="medium",
                risk_priority="p2",
                risk_score=5.0,
                affected_component="synthetic-api-schema",
                description=(
                    "Synthetic scenario: the example API contract has incomplete field "
                    "validation and error-response documentation."
                ),
                remediation_guidance=(
                    "Specify accepted field types, length bounds, and stable validation errors "
                    "in the development contract."
                ),
            ),
            SyntheticFindingFixture(
                fixture_id="api-versioning-policy",
                title="API version retirement policy is unspecified",
                category="Configuration",
                severity="low",
                risk_priority="p3",
                risk_score=2.5,
                affected_component="synthetic-api-version-policy",
                description=(
                    "Synthetic scenario: the sample API design has no documented version "
                    "retirement and client communication policy."
                ),
                remediation_guidance=(
                    "Define version support windows, compatibility expectations, and a client "
                    "notification process."
                ),
            ),
        ),
    ),
    SyntheticAssessmentProfile(
        profile_id="hybrid-governance-basics",
        name="Hybrid governance basics",
        description=(
            "Illustrative web-and-API documentation fixtures for combined assessment records. "
            "The profile contains data only and performs no target interaction."
        ),
        version="1.0",
        compatible_assessment_types=(AssessmentType.HYBRID,),
        fixtures=(
            SyntheticFindingFixture(
                fixture_id="hybrid-ownership",
                title="Application component ownership is unclear",
                category="Governance",
                severity="medium",
                risk_priority="p2",
                risk_score=4.8,
                affected_component="synthetic-application-boundary",
                description=(
                    "Synthetic scenario: the example design does not identify owners for its "
                    "web and API components."
                ),
                remediation_guidance=(
                    "Record accountable owners and escalation contacts in the internal "
                    "development documentation."
                ),
            ),
            SyntheticFindingFixture(
                fixture_id="hybrid-error-policy",
                title="Cross-component error handling is undocumented",
                category="Error Handling",
                severity="low",
                risk_priority="p3",
                risk_score=2.6,
                affected_component="synthetic-web-api-boundary",
                description=(
                    "Synthetic scenario: the sample web and API design does not define a "
                    "consistent error-handling convention."
                ),
                remediation_guidance=(
                    "Document consistent user-facing errors and internal diagnostic ownership "
                    "across the example components."
                ),
            ),
        ),
    ),
)


def list_profiles() -> SyntheticProfileCatalogRead:
    """Return the read-only, built-in profile catalog."""
    return SyntheticProfileCatalogRead(catalog_version=CATALOG_VERSION, profiles=list(PROFILES))


def get_profile(profile_id: str) -> SyntheticAssessmentProfile | None:
    """Look up one profile by its stable catalog identifier."""
    return next((profile for profile in PROFILES if profile.profile_id == profile_id), None)
