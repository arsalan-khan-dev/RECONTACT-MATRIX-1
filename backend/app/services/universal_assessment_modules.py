"""Modular, passive and safe-method live HTTP/API assessment modules."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.models.synthetic_inventory import InventoryDocumentFormat
from app.services.assessment_adapters import AdapterExecutionError
from app.services.inventory_parsers import InvalidInventoryDocument, parse_openapi_fixture
from app.services.universal_http_engine import (
    DEFAULT_ALLOWED_METHODS,
    HttpResponseData,
    UniversalHttpEngine,
)

__all__ = [
    "COMMON_OPENAPI_PATHS",
    "ModuleDefinition",
    "UNIVERSAL_MODULES",
    "run_universal_modules",
]

VALID_PROVENANCES = frozenset({"live_observed", "inferred", "fixture_only"})
COMMON_OPENAPI_PATHS = (
    "/openapi.json",
    "/swagger.json",
    "/api/openapi.json",
    "/v3/api-docs",
    "/swagger/v1/swagger.json",
)
_SECURITY_HEADERS = (
    "content-security-policy",
    "strict-transport-security",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
)
_RATE_LIMIT_HEADERS = (
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "ratelimit-limit",
    "ratelimit-remaining",
    "ratelimit-reset",
    "retry-after",
)


@dataclass(frozen=True)
class ModuleDefinition:
    """Metadata describing a universal live assessment module."""

    module_id: str
    name: str
    description: str
    category: str
    safe_only: bool = True


UNIVERSAL_MODULES: dict[str, ModuleDefinition] = {
    "http_security_headers": ModuleDefinition(
        module_id="http_security_headers",
        name="HTTP Security Headers & Cookies",
        description="Inspects security headers and Set-Cookie attributes on live responses.",
        category="security_configuration",
    ),
    "tls_configuration": ModuleDefinition(
        module_id="tls_configuration",
        name="TLS Configuration",
        description="Inspects TLS protocol, cipher, and certificate validity metadata.",
        category="transport_security",
    ),
    "cors_configuration": ModuleDefinition(
        module_id="cors_configuration",
        name="CORS Configuration",
        description="Inspects Access-Control-Allow-* headers and optional safe OPTIONS preflight.",
        category="cors_configuration",
    ),
    "openapi_discovery": ModuleDefinition(
        module_id="openapi_discovery",
        name="OpenAPI / Swagger Discovery",
        description="Probes common OpenAPI/Swagger endpoints and parses specs via bounded parser.",
        category="api_inventory",
    ),
    "api_auth_metadata": ModuleDefinition(
        module_id="api_auth_metadata",
        name="API Authentication Metadata",
        description=(
            "Evaluates declared OpenAPI security schemes, requirements, and 401/403 metadata."
        ),
        category="authentication_metadata",
    ),
    "api_response_configuration": ModuleDefinition(
        module_id="api_response_configuration",
        name="API Response Configuration",
        description=(
            "Inspects Content-Type, Cache-Control, Allow, and technology disclosure headers."
        ),
        category="response_configuration",
    ),
    "rate_limit_observation": ModuleDefinition(
        module_id="rate_limit_observation",
        name="Rate Limit Observation",
        description="Passively observes rate-limit headers and 429 status without flooding.",
        category="rate_limiting",
    ),
    "safe_endpoint_discovery": ModuleDefinition(
        module_id="safe_endpoint_discovery",
        name="Safe Endpoint Discovery",
        description="Probes approved safe-method OpenAPI operations within scope and budget.",
        category="endpoint_discovery",
    ),
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _make_observation(
    *,
    module_id: str,
    source_record_id: str,
    finding_type: str,
    title: str,
    description: str,
    severity: str,
    category: str,
    affected_component: str,
    confidence: str,
    evidence_reference: str,
    evidence_description: str,
    evidence_provenance: str,
    remediation_guidance: str,
) -> dict[str, object]:
    if evidence_provenance not in VALID_PROVENANCES:
        raise ValueError(f"Invalid evidence_provenance: {evidence_provenance!r}")
    return {
        "module_id": module_id,
        "source_record_id": source_record_id,
        "finding_type": finding_type,
        "title": title,
        "description": description,
        "severity": severity,
        "category": category,
        "affected_component": affected_component,
        "confidence": confidence,
        "evidence_reference": evidence_reference,
        "evidence_description": evidence_description,
        "evidence_provenance": evidence_provenance,
        "metadata_only": evidence_provenance != "live_observed",
        "remediation_guidance": remediation_guidance,
        "observed_at": _now_iso(),
    }


def _run_http_security_headers(
    responses: list[HttpResponseData],
    *,
    scheme: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    observations: list[dict[str, object]] = []
    if not responses:
        return {"status": "not_observed", "reason": "No live HTTP responses were captured."}, []

    primary = responses[0]
    present_map = {hdr: primary.header(hdr) is not None for hdr in _SECURITY_HEADERS}
    missing = [hdr for hdr, present in present_map.items() if not present]
    if scheme == "http" and "strict-transport-security" in missing:
        missing_for_finding = [hdr for hdr in missing if hdr != "strict-transport-security"]
    else:
        missing_for_finding = missing

    if missing_for_finding:
        observations.append(
            _make_observation(
                module_id="http_security_headers",
                source_record_id="live-security-headers-missing",
                finding_type="web.security_headers.missing",
                title="One or more security headers were not observed",
                description=(
                    "The live HTTP response omitted one or more recommended security headers."
                ),
                severity="info",
                category="security_configuration",
                affected_component=primary.url,
                confidence="confirmed",
                evidence_reference="live-security-headers-missing",
                evidence_description=f"Missing headers: {', '.join(missing_for_finding)}",
                evidence_provenance="live_observed",
                remediation_guidance=(
                    "Review each header for application and deployment relevance "
                    "before remediation."
                ),
            )
        )

    cookie_issues: list[str] = []
    cookies_inspected = 0
    for resp in responses:
        for cookie in resp.header_list("set-cookie"):
            cookies_inspected += 1
            lowered = cookie.casefold()
            if "secure" not in lowered:
                cookie_issues.append("secure")
            if "httponly" not in lowered:
                cookie_issues.append("httponly")
            if "samesite=" not in lowered:
                cookie_issues.append("samesite")
    unique_cookie_issues = sorted(set(cookie_issues))
    if unique_cookie_issues:
        observations.append(
            _make_observation(
                module_id="http_security_headers",
                source_record_id="live-cookie-attributes-incomplete",
                finding_type="web.cookie_attributes.incomplete",
                title="Cookie security attributes were incomplete",
                description="One or more Set-Cookie attributes were absent on live responses.",
                severity="info",
                category="session_configuration",
                affected_component=primary.url,
                confidence="confirmed",
                evidence_reference="live-cookie-attributes-incomplete",
                evidence_description=f"Absent attributes: {', '.join(unique_cookie_issues)}",
                evidence_provenance="live_observed",
                remediation_guidance=(
                    "Apply Secure, HttpOnly, and SameSite attributes to session cookies."
                ),
            )
        )

    return {
        "status": "assessed",
        "url": primary.url,
        "headers_present": present_map,
        "cookies_inspected": cookies_inspected,
        "missing_cookie_attributes": unique_cookie_issues,
    }, observations


def _run_tls_configuration(
    responses: list[HttpResponseData],
    *,
    scheme: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if scheme != "https":
        return {
            "status": "not_applicable",
            "reason": "Target uses HTTP; TLS is not applicable.",
        }, []

    tls_samples = [resp.tls_info for resp in responses if resp.tls_info]
    if not tls_samples:
        return {
            "status": "inferred",
            "https_scheme": True,
            "reason": (
                "HTTPS transport succeeded, but low-level TLS socket metadata was unavailable."
            ),
        }, []

    sample = tls_samples[0]
    observations: list[dict[str, object]] = []
    protocol = str(sample.get("protocol") or "")
    if protocol in {"TLSv1", "TLSv1.1", "SSLv3"}:
        observations.append(
            _make_observation(
                module_id="tls_configuration",
                source_record_id="live-tls-legacy-protocol",
                finding_type="tls.protocol.legacy",
                title="Legacy TLS protocol negotiated",
                description=f"The target negotiated {protocol}, which is deprecated.",
                severity="medium",
                category="transport_security",
                affected_component=responses[0].url,
                confidence="confirmed",
                evidence_reference="live-tls-legacy-protocol",
                evidence_description=f"Negotiated protocol: {protocol}",
                evidence_provenance="live_observed",
                remediation_guidance="Disable TLS 1.0/1.1 and enforce TLS 1.2 or TLS 1.3.",
            )
        )

    return {
        "status": "assessed",
        "protocol": sample.get("protocol"),
        "cipher": sample.get("cipher"),
        "not_before": sample.get("not_before"),
        "not_after": sample.get("not_after"),
    }, observations


def _run_cors_configuration(
    engine: UniversalHttpEngine,
    responses: list[HttpResponseData],
    *,
    entry_path: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    observations: list[dict[str, object]] = []
    if (
        "OPTIONS" in engine.policy.allowed_methods
        and engine.result.actual_requests_made < engine.policy.max_requests
    ):
        opt_resp = engine.request("OPTIONS", entry_path)
        if opt_resp is not None:
            responses = [*responses, opt_resp]

    wildcard_found = False
    wildcard_with_creds = False
    observed_origins: list[str] = []

    for resp in responses:
        acao = resp.header("access-control-allow-origin")
        acac = resp.header("access-control-allow-credentials")
        if acao is not None:
            observed_origins.append(acao)
        if acao == "*" and str(acac).lower() == "true":
            wildcard_with_creds = True
            observations.append(
                _make_observation(
                    module_id="cors_configuration",
                    source_record_id=f"live-cors-wildcard-creds-{len(observations)}",
                    finding_type="web.cors.wildcard_credentials",
                    title="Wildcard CORS origin combined with credential allowance",
                    description=(
                        "Live response returned Access-Control-Allow-Origin: * with credentials."
                    ),
                    severity="low",
                    category="cors_configuration",
                    affected_component=resp.url,
                    confidence="confirmed",
                    evidence_reference="live-cors-wildcard-credentials",
                    evidence_description=(
                        "Access-Control-Allow-Origin=*; Access-Control-Allow-Credentials=true"
                    ),
                    evidence_provenance="live_observed",
                    remediation_guidance="Restrict CORS origins to explicitly approved domains.",
                )
            )
        elif acao == "*":
            wildcard_found = True
            observations.append(
                _make_observation(
                    module_id="cors_configuration",
                    source_record_id=f"live-cors-wildcard-{len(observations)}",
                    finding_type="web.cors.wildcard_origin",
                    title="Wildcard CORS origin observed",
                    description=(
                        "Live response allows all CORS origins via "
                        "Access-Control-Allow-Origin: *."
                    ),
                    severity="info",
                    category="cors_configuration",
                    affected_component=resp.url,
                    confidence="confirmed",
                    evidence_reference="live-cors-wildcard-origin",
                    evidence_description="Access-Control-Allow-Origin=*",
                    evidence_provenance="live_observed",
                    remediation_guidance=(
                        "Restrict CORS origins if the endpoint serves sensitive data."
                    ),
                )
            )

    return {
        "status": "assessed",
        "observed_allow_origins": sorted(set(observed_origins)),
        "wildcard_origin": wildcard_found,
        "wildcard_with_credentials": wildcard_with_creds,
    }, observations


def _try_parse_openapi(text: str) -> tuple[str, str, list[dict[str, Any]], dict[str, Any]] | None:
    for fmt in (InventoryDocumentFormat.JSON, InventoryDocumentFormat.YAML):
        try:
            version, title, operations = parse_openapi_fixture(text, fmt)
            raw_doc: dict[str, Any] = {}
            if fmt == InventoryDocumentFormat.JSON:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    raw_doc = parsed
            return version, title, operations, raw_doc
        except (InvalidInventoryDocument, ValueError, TypeError):
            continue
    return None


def _run_openapi_discovery(
    engine: UniversalHttpEngine,
    *,
    existing_responses: list[HttpResponseData],
    openapi_fixture: str | None = None,
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, Any]], str | None]:
    observations: list[dict[str, object]] = []
    discovered_operations: list[dict[str, Any]] = []
    discovered_url: str | None = None
    spec_version: str | None = None
    spec_title: str | None = None
    probed_paths: list[str] = []
    provenance = "live_observed"

    # First inspect already-fetched responses for OpenAPI JSON/YAML.
    for resp in existing_responses:
        if resp.status_code == 200:
            parsed = _try_parse_openapi(resp.text())
            if parsed is not None:
                spec_version, spec_title, discovered_operations, _ = parsed
                discovered_url = resp.url
                break

    # Probe common OpenAPI paths within budget if not yet discovered.
    if discovered_url is None:
        for path in COMMON_OPENAPI_PATHS:
            if engine.result.actual_requests_made >= engine.policy.max_requests:
                break
            probed_paths.append(path)
            resp = engine.request("GET", path)
            if resp is not None and resp.status_code == 200:
                parsed = _try_parse_openapi(resp.text())
                if parsed is not None:
                    spec_version, spec_title, discovered_operations, _ = parsed
                    discovered_url = resp.url
                    break

    if discovered_url is None and openapi_fixture:
        parsed = _try_parse_openapi(openapi_fixture)
        if parsed is not None:
            spec_version, spec_title, discovered_operations, _ = parsed
            discovered_url = "fixture://openapi"
            provenance = "fixture_only"

    if discovered_url is not None:
        observations.append(
            _make_observation(
                module_id="openapi_discovery",
                source_record_id="openapi-spec-discovered",
                finding_type="api.openapi.discovered",
                title="OpenAPI specification discovered",
                description=(
                    f"Discovered {spec_version} specification ({spec_title}) with "
                    f"{len(discovered_operations)} operation(s)."
                ),
                severity="info",
                category="api_inventory",
                affected_component=discovered_url,
                confidence="confirmed",
                evidence_reference="openapi-spec-discovered",
                evidence_description=(
                    f"version={spec_version}; title={spec_title}; "
                    f"operations={len(discovered_operations)}"
                ),
                evidence_provenance=provenance,
                remediation_guidance=(
                    "Ensure publicly exposed OpenAPI specs only document intended public endpoints."
                ),
            )
        )

    return (
        {
            "status": "discovered" if discovered_url else "not_found",
            "discovered_url": discovered_url,
            "spec_version": spec_version,
            "title": spec_title,
            "operation_count": len(discovered_operations),
            "probed_paths": probed_paths,
            "provenance": provenance if discovered_url else None,
        },
        observations,
        discovered_operations,
        discovered_url,
    )


def _run_api_auth_metadata(
    operations: list[dict[str, Any]],
    responses: list[HttpResponseData],
    *,
    spec_url: str | None,
    from_fixture: bool = False,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    observations: list[dict[str, object]] = []
    www_authenticate_urls = [
        resp.url for resp in responses if resp.header("www-authenticate") is not None
    ]

    if not operations:
        return {
            "status": "not_assessed",
            "reason": "No OpenAPI specification was available for auth metadata inspection.",
            "www_authenticate_observed": bool(www_authenticate_urls),
        }, observations

    schemes: dict[str, str] = {}
    protected = 0
    declared_ops = 0
    for op in operations:
        if op.get("security_declared"):
            declared_ops += 1
        if op.get("auth_required"):
            protected += 1
        for scheme in op.get("security_schemes", []):
            schemes[scheme["name"]] = scheme["type"]

    provenance = "fixture_only" if from_fixture else "inferred"
    target = spec_url or (responses[0].url if responses else "openapi")

    if not schemes:
        status = "not_declared"
        observations.append(
            _make_observation(
                module_id="api_auth_metadata",
                source_record_id="api-auth-metadata-missing",
                finding_type="api.auth_metadata.not_declared",
                title="Authentication scheme metadata not declared in OpenAPI spec",
                description=(
                    "The OpenAPI specification declares no securitySchemes; "
                    "runtime authentication was not tested."
                ),
                severity="info",
                category="authentication_metadata",
                affected_component=target,
                confidence="tentative",
                evidence_reference="api-auth-metadata-missing",
                evidence_description=f"0 securitySchemes across {len(operations)} operations.",
                evidence_provenance=provenance,
                remediation_guidance="Document applicable authentication schemes in OpenAPI.",
            )
        )
    elif protected == 0:
        status = "declared_unapplied"
        observations.append(
            _make_observation(
                module_id="api_auth_metadata",
                source_record_id="api-auth-requirements-unapplied",
                finding_type="api.auth_metadata.unapplied",
                title="Authentication schemes declared but not required by operations",
                description="Security schemes exist in the spec, but no operation requires them.",
                severity="info",
                category="authentication_metadata",
                affected_component=target,
                confidence="tentative",
                evidence_reference="api-auth-requirements-unapplied",
                evidence_description=f"{len(schemes)} scheme(s) declared; 0 protected operations.",
                evidence_provenance=provenance,
                remediation_guidance="Review operation-level security requirements.",
            )
        )
    else:
        status = "present"

    return {
        "status": status,
        "scheme_count": len(schemes),
        "declared_operation_count": declared_ops,
        "protected_operation_count": protected,
        "operation_count": len(operations),
        "www_authenticate_observed": bool(www_authenticate_urls),
    }, observations


def _run_api_response_configuration(
    responses: list[HttpResponseData],
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if not responses:
        return {"status": "not_observed"}, []

    observations: list[dict[str, object]] = []
    disclosed_headers: set[str] = set()
    unsafe_advertised: set[str] = set()
    missing_content_type = 0

    for resp in responses:
        if resp.header("content-type") is None:
            missing_content_type += 1
        for hdr in ("server", "x-powered-by", "x-debug-token"):
            if resp.header(hdr) is not None:
                disclosed_headers.add(hdr)
        allow = resp.header("allow")
        if allow:
            methods = {item.strip().upper() for item in allow.split(",") if item.strip()}
            unsafe_advertised.update(methods - DEFAULT_ALLOWED_METHODS)

    primary_url = responses[0].url
    if disclosed_headers:
        observations.append(
            _make_observation(
                module_id="api_response_configuration",
                source_record_id="live-tech-disclosure-headers",
                finding_type="web.information_disclosure.technology_headers",
                title="Technology-identifying response headers observed",
                description="Live responses included server or framework-identifying headers.",
                severity="info",
                category="information_disclosure",
                affected_component=primary_url,
                confidence="confirmed",
                evidence_reference="live-tech-disclosure-headers",
                evidence_description=f"Headers observed: {', '.join(sorted(disclosed_headers))}",
                evidence_provenance="live_observed",
                remediation_guidance="Remove unnecessary Server or X-Powered-By headers.",
            )
        )

    if unsafe_advertised:
        observations.append(
            _make_observation(
                module_id="api_response_configuration",
                source_record_id="live-unsafe-methods-advertised",
                finding_type="web.http_methods.unsafe_advertised",
                title="State-changing HTTP methods advertised in Allow header",
                description=(
                    "Allow header advertised methods beyond GET/HEAD/OPTIONS; none were executed."
                ),
                severity="info",
                category="http_method_configuration",
                affected_component=primary_url,
                confidence="confirmed",
                evidence_reference="live-unsafe-methods-advertised",
                evidence_description=f"Advertised methods: {', '.join(sorted(unsafe_advertised))}",
                evidence_provenance="live_observed",
                remediation_guidance="Verify state-changing methods are intentionally enabled.",
            )
        )

    return {
        "status": "assessed",
        "responses_inspected": len(responses),
        "missing_content_type_count": missing_content_type,
        "disclosed_headers": sorted(disclosed_headers),
        "unsafe_methods_advertised": sorted(unsafe_advertised),
    }, observations


def _run_rate_limit_observation(
    responses: list[HttpResponseData],
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if not responses:
        return {"status": "not_observed"}, []

    observed_headers: set[str] = set()
    status_429 = False
    for resp in responses:
        if resp.status_code == 429:
            status_429 = True
        for hdr in _RATE_LIMIT_HEADERS:
            if resp.header(hdr) is not None:
                observed_headers.add(hdr)

    observations: list[dict[str, object]] = []
    if not observed_headers and not status_429:
        observations.append(
            _make_observation(
                module_id="rate_limit_observation",
                source_record_id="rate-limit-headers-not-observed",
                finding_type="api.rate_limit.headers_not_observed",
                title="Rate-limit response headers were not observed",
                description=(
                    "Bounded passive requests did not observe standard rate-limit headers; "
                    "server-side rate limiting may still exist."
                ),
                severity="info",
                category="rate_limiting",
                affected_component=responses[0].url,
                confidence="tentative",
                evidence_reference="rate-limit-headers-not-observed",
                evidence_description=(
                    f"Inspected {len(responses)} bounded response(s); "
                    "no rate-limit headers present."
                ),
                evidence_provenance="inferred",
                remediation_guidance=(
                    "Verify API rate-limiting policies and consider exposing "
                    "standard RateLimit headers."
                ),
            )
        )

    return {
        "status": "assessed",
        "rate_limit_headers_observed": sorted(observed_headers),
        "status_429_observed": status_429,
    }, observations


def _run_safe_endpoint_discovery(
    engine: UniversalHttpEngine,
    operations: list[dict[str, Any]],
    *,
    probe_budget: int,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    probed: list[dict[str, object]] = []
    skipped_out_of_scope: list[dict[str, str]] = []
    rejected_unsafe_methods: list[dict[str, str]] = []
    budget_exhausted = False

    for op in operations:
        method = str(op["method"].value).upper()
        path = str(op["path"])

        if method not in engine.policy.allowed_methods:
            rejected_unsafe_methods.append(
                {"method": method, "path": path, "reason": "unsafe_http_method"}
            )
            continue

        if "{" in path or "}" in path:
            skipped_out_of_scope.append(
                {"method": method, "path": path, "reason": "unresolved_path_parameters"}
            )
            continue

        if (
            len(probed) >= probe_budget
            or engine.result.actual_requests_made >= engine.policy.max_requests
        ):
            budget_exhausted = True
            skipped_out_of_scope.append(
                {"method": method, "path": path, "reason": "budget_exhausted"}
            )
            continue

        before_skipped = engine.result.skipped_requests
        resp = engine.request(method, path)
        if resp is None:
            has_skip = (
                engine.result.requests_executed
                and engine.result.skipped_requests > before_skipped
            )
            reason = (
                engine.result.requests_executed[-1].reason
                if has_skip
                else "request_failed_or_skipped"
            )
            skipped_out_of_scope.append(
                {"method": method, "path": path, "reason": str(reason or "out_of_scope")}
            )
            continue

        probed.append(
            {
                "method": method,
                "path": path,
                "url": resp.url,
                "status_code": resp.status_code,
                "content_type": resp.header("content-type"),
            }
        )

    return {
        "status": "assessed",
        "probed_operations": probed,
        "skipped_out_of_scope": skipped_out_of_scope,
        "rejected_unsafe_methods": rejected_unsafe_methods,
        "probe_budget": probe_budget,
        "requests_used": len(probed),
        "budget_exhausted": budget_exhausted,
    }, []


def run_universal_modules(
    engine: UniversalHttpEngine,
    *,
    selected_modules: Sequence[str] | None = None,
    entry_paths: Sequence[str] = ("/",),
    openapi_probe_budget: int = 5,
    openapi_fixture: str | None = None,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Execute selected universal assessment modules using the bounded HTTP engine."""
    if selected_modules is None:
        modules_to_run = list(UNIVERSAL_MODULES.keys())
    else:
        modules_to_run = [str(m).strip() for m in selected_modules if str(m).strip()]
        unknown = [m for m in modules_to_run if m not in UNIVERSAL_MODULES]
        if unknown:
            raise AdapterExecutionError(
                "invalid_module",
                f"Unknown assessment module(s): {', '.join(unknown)}",
            )

    # Fetch initial entry path(s) to seed live responses.
    for path in entry_paths:
        if engine.result.actual_requests_made >= engine.policy.max_requests:
            break
        engine.request("GET", path)

    checks: dict[str, object] = {}
    observations: list[dict[str, object]] = []
    discovered_operations: list[dict[str, Any]] = []
    discovered_spec_url: str | None = None
    spec_from_fixture = False

    def _live_responses() -> list[HttpResponseData]:
        return list(engine.result.responses.values())

    if "http_security_headers" in modules_to_run:
        chk, obs = _run_http_security_headers(
            _live_responses(), scheme=engine.policy.allowed_scheme
        )
        checks["http_security_headers"] = chk
        observations.extend(obs)

    if "tls_configuration" in modules_to_run:
        chk, obs = _run_tls_configuration(
            _live_responses(), scheme=engine.policy.allowed_scheme
        )
        checks["tls_configuration"] = chk
        observations.extend(obs)

    if "cors_configuration" in modules_to_run:
        first_entry = entry_paths[0] if entry_paths else "/"
        chk, obs = _run_cors_configuration(engine, _live_responses(), entry_path=first_entry)
        checks["cors_configuration"] = chk
        observations.extend(obs)

    if "openapi_discovery" in modules_to_run or any(
        m in modules_to_run for m in ("api_auth_metadata", "safe_endpoint_discovery")
    ):
        if "openapi_discovery" in modules_to_run:
            chk, obs, discovered_operations, discovered_spec_url = _run_openapi_discovery(
                engine,
                existing_responses=_live_responses(),
                openapi_fixture=openapi_fixture,
            )
            checks["openapi_discovery"] = chk
            observations.extend(obs)
            spec_from_fixture = chk.get("provenance") == "fixture_only"
        elif openapi_fixture:
            parsed = _try_parse_openapi(openapi_fixture)
            if parsed is not None:
                _, _, discovered_operations, _ = parsed
                discovered_spec_url = "fixture://openapi"
                spec_from_fixture = True

    if "safe_endpoint_discovery" in modules_to_run:
        chk, obs = _run_safe_endpoint_discovery(
            engine,
            discovered_operations,
            probe_budget=openapi_probe_budget,
        )
        checks["safe_endpoint_discovery"] = chk
        observations.extend(obs)

    if "api_auth_metadata" in modules_to_run:
        chk, obs = _run_api_auth_metadata(
            discovered_operations,
            _live_responses(),
            spec_url=discovered_spec_url,
            from_fixture=spec_from_fixture,
        )
        checks["api_auth_metadata"] = chk
        observations.extend(obs)

    if "api_response_configuration" in modules_to_run:
        chk, obs = _run_api_response_configuration(_live_responses())
        checks["api_response_configuration"] = chk
        observations.extend(obs)

    if "rate_limit_observation" in modules_to_run:
        chk, obs = _run_rate_limit_observation(_live_responses())
        checks["rate_limit_observation"] = chk
        observations.extend(obs)

    return checks, observations
