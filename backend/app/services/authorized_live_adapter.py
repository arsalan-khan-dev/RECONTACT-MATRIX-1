"""Authorized live HTTP/HTTPS assessment adapter wrapping UniversalHttpEngine."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from app.services.assessment_adapters import AdapterExecutionError, AdapterManifest
from app.services.universal_assessment_modules import UNIVERSAL_MODULES, run_universal_modules
from app.services.universal_http_engine import (
    DEFAULT_ALLOWED_METHODS,
    MAX_REQUEST_TIMEOUT_SECONDS,
    MAX_RESPONSE_BYTES_LIMIT,
    HostnameResolver,
    HttpExecutionPolicy,
    ScopeCallback,
    UniversalHttpEngine,
)

__all__ = [
    "LIVE_ADAPTER_ID",
    "LIVE_MANIFEST",
    "AuthorizedLiveAdapter",
]

LIVE_ADAPTER_ID = "authorized.live-http.v1"

LIVE_MANIFEST = AdapterManifest(
    adapter_id=LIVE_ADAPTER_ID,
    execution_mode="authorized_live",
    display_name="Authorized Live HTTP/HTTPS Assessment",
    enabled=True,
    network_boundary=(
        "Scope-validated, rate-limited, non-redirecting GET/HEAD/OPTIONS requests "
        "to authorized public HTTPS targets or explicitly allowlisted private lab hosts"
    ),
    capabilities=tuple(UNIVERSAL_MODULES.keys()),
    limitations=(
        "Executes only safe read-only HTTP methods (GET, HEAD, OPTIONS) within request budget.",
        "Redirects are never followed and are recorded as skipped.",
        "External targets require HTTPS and globally routable public IP addresses.",
        "Private/loopback HTTP targets require explicit lab opt-in and host:port allowlisting.",
    ),
)


class AuthorizedLiveAdapter:
    """Target-independent authorized live HTTP/HTTPS assessment adapter."""

    manifest = LIVE_MANIFEST

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        resolver: HostnameResolver | None = None,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._transport = transport
        self._resolver = resolver
        self._sleep = sleep
        self._clock = clock

    def execute(
        self,
        *,
        target_url: str,
        validate_scope: ScopeCallback,
        is_cancelled: Callable[[], bool] | None = None,
        selected_modules: Sequence[str] | None = None,
        allowed_path_prefixes: tuple[str, ...] = ("/",),
        excluded_paths: tuple[str, ...] = (),
        allowed_methods: frozenset[str] = DEFAULT_ALLOWED_METHODS,
        allow_private_lab_hosts: bool = False,
        allowed_lab_identifiers: frozenset[str] = frozenset(),
        max_requests: int = 20,
        max_requests_per_sec: float = 2.0,
        request_timeout_seconds: float = MAX_REQUEST_TIMEOUT_SECONDS,
        max_response_bytes: int = MAX_RESPONSE_BYTES_LIMIT,
        entry_paths: Sequence[str] = ("/",),
        openapi_probe_budget: int = 5,
        openapi_fixture: str | None = None,
    ) -> dict[str, object]:
        """Run bounded live HTTP assessment modules and return a structured result summary."""
        parsed = urlsplit(target_url.strip())
        scheme = parsed.scheme.lower()
        hostname = (parsed.hostname or "").lower()
        if scheme not in {"http", "https"} or not hostname:
            raise AdapterExecutionError(
                "invalid_target_url",
                "target_url must be a valid http:// or https:// URL with a hostname.",
            )
        port = parsed.port or (443 if scheme == "https" else 80)

        try:
            policy = HttpExecutionPolicy(
                allowed_hostname=hostname,
                allowed_port=port,
                allowed_scheme=scheme,
                allowed_path_prefixes=allowed_path_prefixes,
                excluded_paths=excluded_paths,
                allowed_methods=allowed_methods,
                allow_private_lab_hosts=allow_private_lab_hosts,
                allowed_lab_identifiers=allowed_lab_identifiers,
                max_requests=max_requests,
                max_requests_per_sec=max_requests_per_sec,
                request_timeout_seconds=request_timeout_seconds,
                max_response_bytes=max_response_bytes,
            )
        except ValueError as exc:
            raise AdapterExecutionError("invalid_execution_policy", str(exc)) from exc

        resolved_modules = (
            list(UNIVERSAL_MODULES.keys())
            if selected_modules is None
            else [str(m).strip() for m in selected_modules if str(m).strip()]
        )

        with UniversalHttpEngine(
            policy,
            validate_scope=validate_scope,
            is_cancelled=is_cancelled,
            transport=self._transport,
            resolver=self._resolver,
            sleep=self._sleep,
            clock=self._clock,
        ) as engine:
            checks, observations = run_universal_modules(
                engine,
                selected_modules=resolved_modules,
                entry_paths=entry_paths,
                openapi_probe_budget=openapi_probe_budget,
                openapi_fixture=openapi_fixture,
            )
            exec_summary = engine.result.summary()

        live_evidence_count = sum(
            1 for obs in observations if obs.get("evidence_provenance") == "live_observed"
        )
        inferred_count = sum(
            1 for obs in observations if obs.get("evidence_provenance") == "inferred"
        )
        fixture_only_count = sum(
            1 for obs in observations if obs.get("evidence_provenance") == "fixture_only"
        )

        return {
            "adapter_id": self.manifest.adapter_id,
            "execution_mode": self.manifest.execution_mode,
            "target_url": policy.base_url,
            "selected_modules": resolved_modules,
            "actual_requests_made": exec_summary["actual_requests_made"],
            "successful_requests": exec_summary["successful_requests"],
            "failed_requests": exec_summary["failed_requests"],
            "skipped_requests": exec_summary["skipped_requests"],
            "requests_executed": exec_summary["requests_executed"],
            "live_evidence_count": live_evidence_count,
            "inferred_count": inferred_count,
            "fixture_only_count": fixture_only_count,
            "checks": checks,
            "observations": observations,
            "observed_at": datetime.now(UTC).isoformat(),
        }
