"""Exact allowlist and bounded message contract for synthetic-only run execution."""

import re
from dataclasses import dataclass
from uuid import UUID

from app.core.correlation import is_valid_correlation_id

SYNTHETIC_RUN_TASK_NAME = "synthetic.run"
SYNTHETIC_PROFILE_ID = "synthetic_only"
SYNTHETIC_PROFILE_VERSION = "1"
MAX_SYNTHETIC_PAYLOAD_FIELDS = 8
MAX_SYNTHETIC_PAYLOAD_BYTES = 4096

_PLAN_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SyntheticProfile:
    profile_id: str
    version: str
    task_name: str


SYNTHETIC_PROFILES = {
    SYNTHETIC_PROFILE_ID: SyntheticProfile(
        profile_id=SYNTHETIC_PROFILE_ID,
        version=SYNTHETIC_PROFILE_VERSION,
        task_name=SYNTHETIC_RUN_TASK_NAME,
    )
}


def resolve_synthetic_profile(profile_id: str, profile_version: str) -> SyntheticProfile:
    """Resolve the sole executable profile; all other profile/version pairs fail closed."""
    profile = SYNTHETIC_PROFILES.get(profile_id)
    if profile is None or profile.version != profile_version:
        raise ValueError("Synthetic run profile is not allowlisted.")
    return profile


def synthetic_run_payload(
    *,
    run_id: UUID,
    workspace_id: UUID,
    plan_hash: str,
    profile_id: str,
    profile_version: str,
    correlation_id: str,
    attempt_number: int,
) -> dict[str, str | int]:
    resolve_synthetic_profile(profile_id, profile_version)
    payload: dict[str, str | int] = {
        "run_id": str(run_id),
        "workspace_id": str(workspace_id),
        "plan_hash": plan_hash,
        "profile_id": profile_id,
        "profile_version": profile_version,
        "correlation_id": correlation_id,
        "attempt_number": attempt_number,
    }
    validate_synthetic_run_payload(payload)
    return payload


def validate_synthetic_run_payload(payload: dict) -> dict[str, str | int]:
    """Validate the exact bounded kwargs accepted by ``synthetic.run``."""
    expected_fields = {
        "run_id",
        "workspace_id",
        "plan_hash",
        "profile_id",
        "profile_version",
        "correlation_id",
        "attempt_number",
    }
    if not isinstance(payload, dict) or set(payload) != expected_fields:
        raise ValueError("Synthetic run payload fields are invalid.")
    if len(payload) > MAX_SYNTHETIC_PAYLOAD_FIELDS:
        raise ValueError("Synthetic run payload field count exceeds the bound.")

    run_id = payload["run_id"]
    workspace_id = payload["workspace_id"]
    plan_hash = payload["plan_hash"]
    profile_id = payload["profile_id"]
    profile_version = payload["profile_version"]
    correlation_id = payload["correlation_id"]
    attempt_number = payload["attempt_number"]
    if not isinstance(run_id, str) or str(UUID(run_id)) != run_id:
        raise ValueError("Synthetic run ID is invalid.")
    if not isinstance(workspace_id, str) or str(UUID(workspace_id)) != workspace_id:
        raise ValueError("Synthetic workspace ID is invalid.")
    if not isinstance(plan_hash, str) or not _PLAN_HASH_PATTERN.fullmatch(plan_hash):
        raise ValueError("Synthetic run plan hash is invalid.")
    if not isinstance(profile_id, str) or not isinstance(profile_version, str):
        raise ValueError("Synthetic run profile is invalid.")
    resolve_synthetic_profile(profile_id, profile_version)
    if not isinstance(correlation_id, str) or not is_valid_correlation_id(correlation_id):
        raise ValueError("Synthetic run correlation ID is invalid.")
    if type(attempt_number) is not int or not 1 <= attempt_number <= 5:
        raise ValueError("Synthetic run attempt number is invalid.")
    if sum(len(str(key)) + len(str(value)) for key, value in payload.items()) > (
        MAX_SYNTHETIC_PAYLOAD_BYTES
    ):
        raise ValueError("Synthetic run payload exceeds the byte bound.")
    return {
        "run_id": run_id,
        "workspace_id": workspace_id,
        "plan_hash": plan_hash,
        "profile_id": profile_id,
        "profile_version": profile_version,
        "correlation_id": correlation_id,
        "attempt_number": attempt_number,
    }
