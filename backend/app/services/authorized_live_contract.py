"""Strict outbox contract for authorized live HTTP assessment runs."""

import re
from uuid import UUID

from app.core.hostnames import normalize_exact_hostname

AUTHORIZED_LIVE_MODE = "authorized_live"
AUTHORIZED_LIVE_ADAPTER_ID = "authorized.live-http.v1"
AUTHORIZED_LIVE_TASK_NAME = "authorized_live.run"

_PLAN_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def authorized_live_run_payload(
    *,
    run_id: UUID,
    workspace_id: UUID,
    plan_hash: str,
    hostname: str,
    correlation_id: str,
    attempt_number: int,
) -> dict[str, object]:
    if not _PLAN_HASH_PATTERN.fullmatch(plan_hash):
        raise ValueError("Authorized live plan hash is invalid.")
    if normalize_exact_hostname(hostname) != hostname:
        raise ValueError("Authorized live hostname is not canonical.")
    if not 8 <= len(correlation_id) <= 64:
        raise ValueError("Authorized live correlation ID is invalid.")
    if not 1 <= attempt_number <= 5:
        raise ValueError("Authorized live attempt number is invalid.")
    return {
        "run_id": str(run_id),
        "workspace_id": str(workspace_id),
        "plan_hash": plan_hash,
        "hostname": hostname,
        "correlation_id": correlation_id,
        "attempt_number": attempt_number,
    }


def validate_authorized_live_run_payload(payload: object) -> dict[str, object]:
    required = {
        "run_id",
        "workspace_id",
        "plan_hash",
        "hostname",
        "correlation_id",
        "attempt_number",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("Authorized live task payload shape is invalid.")
    if not isinstance(payload["run_id"], str):
        raise ValueError("Authorized live run ID is invalid.")
    UUID(payload["run_id"])
    if not isinstance(payload["workspace_id"], str):
        raise ValueError("Authorized live workspace ID is invalid.")
    UUID(payload["workspace_id"])
    if not isinstance(payload["plan_hash"], str) or not _PLAN_HASH_PATTERN.fullmatch(
        payload["plan_hash"]
    ):
        raise ValueError("Authorized live plan hash is invalid.")
    if not isinstance(payload["hostname"], str):
        raise ValueError("Authorized live hostname is invalid.")
    if normalize_exact_hostname(payload["hostname"]) != payload["hostname"]:
        raise ValueError("Authorized live hostname is not canonical.")
    if (
        not isinstance(payload["correlation_id"], str)
        or not 8 <= len(payload["correlation_id"]) <= 64
    ):
        raise ValueError("Authorized live correlation ID is invalid.")
    if (
        not isinstance(payload["attempt_number"], int)
        or isinstance(payload["attempt_number"], bool)
        or not 1 <= payload["attempt_number"] <= 5
    ):
        raise ValueError("Authorized live attempt number is invalid.")
    return payload
