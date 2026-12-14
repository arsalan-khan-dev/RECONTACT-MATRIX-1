"""API v1 router aggregator."""

from fastapi import APIRouter

from app.api.v1 import (
    assessment_adapters,
    assessment_history,
    assessment_runs,
    assessments,
    audit_logs,
    auth,
    dashboard,
    findings,
    health,
    protocol_inventory,
    reports,
    scope_policies,
    security_intelligence,
    synthetic_inventory,
    synthetic_profiles,
    target_credentials,
    targets,
    users,
    workspaces,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(targets.router)
api_v1_router.include_router(target_credentials.router)
api_v1_router.include_router(scope_policies.router)
api_v1_router.include_router(audit_logs.router)
api_v1_router.include_router(assessment_history.router)
api_v1_router.include_router(assessment_adapters.router)
api_v1_router.include_router(assessments.router)
api_v1_router.include_router(assessment_runs.router)
api_v1_router.include_router(findings.router)
api_v1_router.include_router(security_intelligence.router)
api_v1_router.include_router(synthetic_profiles.router)
api_v1_router.include_router(synthetic_inventory.router)
api_v1_router.include_router(protocol_inventory.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(reports.router)
