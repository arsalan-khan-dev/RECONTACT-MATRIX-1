"""API v1 router aggregator."""

from fastapi import APIRouter

from app.api.v1 import audit_logs, auth, health, scope_policies, targets, users

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(targets.router)
api_v1_router.include_router(scope_policies.router)
api_v1_router.include_router(audit_logs.router)
