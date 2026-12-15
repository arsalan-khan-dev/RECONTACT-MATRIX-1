"""Shared passive finding/evidence normalization for web and REST fixture checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    check_version: str
    category: str
    title: str
    severity: str
    confidence: str
    affected_url: str
    summary: str
    evidence_reference: str
    evidence_description: str
    remediation_guidance: str
    observed_at: str

    def as_observation(self) -> dict[str, object]:
        return {
            "source_record_id": self.evidence_reference,
            "finding_type": self.check_id,
            "title": self.title,
            "description": self.summary,
            "severity": self.severity,
            "category": self.category,
            "affected_component": self.affected_url,
            "confidence": self.confidence,
            "confidence_basis": "Observed directly from the bounded fixture response.",
            "evidence_reference": self.evidence_reference,
            "evidence_description": self.evidence_description,
            "evidence_kind": "response_metadata",
            "metadata_only": True,
            "remediation_guidance": self.remediation_guidance,
            "check_id": self.check_id,
            "check_version": self.check_version,
            "observed_at": self.observed_at,
        }


def _observed_at() -> str:
    return datetime.now(UTC).isoformat()


def run_web_response_checks(response: httpx.Response) -> list[CheckResult]:
    """Run passive checks against one bounded web response without network I/O."""
    observed_at = _observed_at()
    url = str(response.request.url)
    headers = {name.lower(): value for name, value in response.headers.multi_items()}
    results: list[CheckResult] = []

    security_headers = (
        "content-security-policy",
        "referrer-policy",
        "strict-transport-security",
        "x-content-type-options",
        "permissions-policy",
    )
    missing = [name for name in security_headers if name not in headers]
    if missing:
        results.append(
            CheckResult(
                check_id="web.security_headers.missing",
                check_version="1.0",
                category="security_configuration",
                title="One or more security headers were not observed",
                severity="info",
                confidence="tentative",
                affected_url=url,
                summary=(
                    "The bounded fixture response omitted one or more security headers. "
                    "Absence alone is not a confirmed vulnerability."
                ),
                evidence_reference="web-security-headers-missing",
                evidence_description=f"Missing headers: {', '.join(missing)}",
                remediation_guidance=(
                    "Review each header for application and deployment relevance "
                    "before remediation."
                ),
                observed_at=observed_at,
            )
        )

    cookies = response.headers.get_list("set-cookie")
    if cookies:
        absent: list[str] = []
        for cookie in cookies:
            lowered = cookie.casefold()
            if "secure" not in lowered:
                absent.append("secure")
            if "httponly" not in lowered:
                absent.append("httponly")
            if "samesite=" not in lowered:
                absent.append("samesite")
        absent = sorted(set(absent))
        if absent:
            results.append(
                CheckResult(
                    check_id="web.cookie_attributes.incomplete",
                    check_version="1.0",
                    category="session_configuration",
                    title="Cookie security attributes were incomplete",
                    severity="info",
                    confidence="tentative",
                    affected_url=url,
                    summary=(
                        "One or more cookie attributes were absent from the fixture Set-Cookie "
                        "metadata. Cookie values were not retained."
                    ),
                    evidence_reference="web-cookie-attributes-incomplete",
                    evidence_description=f"Absent attribute names: {', '.join(absent)}",
                    remediation_guidance=(
                        "Review cookie purpose and HTTPS deployment before applying Secure, "
                        "HttpOnly, or SameSite."
                    ),
                    observed_at=observed_at,
                )
            )

    allow = headers.get("allow")
    if allow:
        methods = {item.strip().upper() for item in allow.split(",") if item.strip()}
        unsafe = sorted(methods.difference({"GET", "HEAD", "OPTIONS"}))
        if unsafe:
            results.append(
                CheckResult(
                    check_id="web.http_methods.unsafe_advertised",
                    check_version="1.0",
                    category="http_method_configuration",
                    title="Unsafe methods were advertised in Allow metadata",
                    severity="info",
                    confidence="tentative",
                    affected_url=url,
                    summary=(
                        "Advertised methods were reported without executing "
                        "state-changing methods."
                    ),
                    evidence_reference="web-http-methods-advertised",
                    evidence_description=f"Advertised unsafe methods: {', '.join(unsafe)}",
                    remediation_guidance="Review whether state-changing methods should be enabled.",
                    observed_at=observed_at,
                )
            )

    content_type = headers.get("content-type")
    if not content_type:
        results.append(
            CheckResult(
                check_id="web.content_type.missing",
                check_version="1.0",
                category="content_configuration",
                title="Response Content-Type was not observed",
                severity="info",
                confidence="tentative",
                affected_url=url,
                summary="The bounded response omitted Content-Type metadata.",
                evidence_reference="web-content-type-missing",
                evidence_description="Content-Type response header was absent.",
                remediation_guidance="Set an appropriate Content-Type for each response.",
                observed_at=observed_at,
            )
        )

    disclosed = sorted(
        name for name in ("server", "x-powered-by", "x-debug-token") if name in headers
    )
    if disclosed:
        results.append(
            CheckResult(
                check_id="web.information_disclosure.technology_headers",
                check_version="1.0",
                category="information_disclosure",
                title="Technology-identifying response headers were observed",
                severity="info",
                confidence="confirmed",
                affected_url=url,
                summary=(
                    "The fixture disclosed one or more technology or "
                    "debug-identifying headers."
                ),
                evidence_reference="web-information-disclosure-headers",
                evidence_description=f"Header names: {', '.join(disclosed)}",
                remediation_guidance=(
                    "Remove unnecessary server or framework identifiers where appropriate."
                ),
                observed_at=observed_at,
            )
        )

    allow_origin = headers.get("access-control-allow-origin")
    allow_credentials = headers.get("access-control-allow-credentials")
    if allow_origin == "*" and str(allow_credentials).lower() == "true":
        results.append(
            CheckResult(
                check_id="web.cors.wildcard_credentials",
                check_version="1.0",
                category="cors_configuration",
                title="Wildcard CORS origin was combined with credential allowance",
                severity="low",
                confidence="tentative",
                affected_url=url,
                summary=(
                    "The fixture response metadata indicates a wildcard CORS origin "
                    "and credentials."
                ),
                evidence_reference="web-cors-wildcard-credentials",
                evidence_description=(
                    "Access-Control-Allow-Origin=*; Access-Control-Allow-Credentials=true"
                ),
                remediation_guidance=(
                    "Restrict CORS origins and review credential-bearing cross-origin access."
                ),
                observed_at=observed_at,
            )
        )
    elif allow_origin == "*":
        results.append(
            CheckResult(
                check_id="web.cors.wildcard_origin",
                check_version="1.0",
                category="cors_configuration",
                title="Wildcard CORS origin was observed",
                severity="info",
                confidence="tentative",
                affected_url=url,
                summary="The fixture response allows all CORS origins.",
                evidence_reference="web-cors-wildcard-origin",
                evidence_description="Access-Control-Allow-Origin=*",
                remediation_guidance=(
                    "Restrict CORS origins to explicitly approved application origins."
                ),
                observed_at=observed_at,
            )
        )

    return results


def run_openapi_metadata_checks(
    document: dict[str, Any], *, affected_url: str
) -> list[CheckResult]:
    """Run passive REST/OpenAPI checks without live endpoint replay."""
    observed_at = _observed_at()
    results: list[CheckResult] = []
    if not isinstance(document, dict):
        return results

    declared_schemes = (
        document.get("components", {}).get("securitySchemes", {})
        or document.get("securityDefinitions", {})
    )
    top_level_security = document.get("security")
    protected_operations = 0
    operation_count = 0
    for path_item in document.get("paths", {}).values():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method.lower() not in {"get", "head", "options", "post", "put", "patch", "delete"}:
                continue
            if not isinstance(operation, dict):
                continue
            operation_count += 1
            effective_security = (
                operation.get("security") if "security" in operation else top_level_security
            )
            if effective_security:
                protected_operations += 1

    if not declared_schemes:
        results.append(
            CheckResult(
                check_id="rest.openapi.security_schemes_missing",
                check_version="1.0",
                category="api_authentication_metadata",
                title="OpenAPI authentication schemes were not declared",
                severity="info",
                confidence="tentative",
                affected_url=affected_url,
                summary=(
                    "The supplied OpenAPI document does not declare security schemes. "
                    "Runtime authentication was not tested."
                ),
                evidence_reference="rest-openapi-security-schemes-missing",
                evidence_description=f"operation_count={operation_count}",
                remediation_guidance=(
                    "Document applicable authentication schemes and operation requirements."
                ),
                observed_at=observed_at,
            )
        )
    elif protected_operations == 0:
        results.append(
            CheckResult(
                check_id="rest.openapi.operation_security_unapplied",
                check_version="1.0",
                category="api_authentication_metadata",
                title="Declared security schemes were not applied to operations",
                severity="info",
                confidence="tentative",
                affected_url=affected_url,
                summary=(
                    "Security schemes exist, but no operation declares security requirements "
                    "in the supplied fixture."
                ),
                evidence_reference="rest-openapi-operation-security-unapplied",
                evidence_description=(
                    f"declared_schemes={len(declared_schemes)};operation_count={operation_count}"
                ),
                remediation_guidance="Review operation-level security declarations.",
                observed_at=observed_at,
            )
        )

    return results
