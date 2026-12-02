"""API v1 router aggregator."""

from fastapi import APIRouter

from app.api.v1 import (
    assessments,
    audit_logs,
    auth,
    findings,
    health,
    scope_policies,
    targets,
    users,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(targets.router)
api_v1_router.include_router(scope_policies.router)
api_v1_router.include_router(audit_logs.router)
api_v1_router.include_router(assessments.router)
api_v1_router.include_router(findings.router)
