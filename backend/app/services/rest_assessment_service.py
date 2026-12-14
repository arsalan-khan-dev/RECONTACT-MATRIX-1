"""Deterministic, non-network checks over OpenAPI and caller-supplied fixtures."""

import hashlib
import json
import re
from collections import defaultdict
from typing import Any

from app.models.synthetic_inventory import InventoryDocumentFormat
from app.schemas.rest_assessment import RestAssessmentFixture
from app.services.cvss31 import calculate_cvss31_base_score
from app.services.inventory_parsers import parse_openapi_fixture

_CVSS_BY_SEVERITY = {
    "info": "CVSS:3.1/AV:N/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:N",
    "low": "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:L/I:N/A:N",
    "medium": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:N",
}
_SECURITY_HEADERS = (
    "content-security-policy",
    "referrer-policy",
    "strict-transport-security",
    "x-content-type-options",
)
_DISCLOSURE_PATTERNS = {
    "stack_trace": re.compile(
        r"(?i)(?:traceback \(most recent call last\)|exception in thread|"
        r"(?:^|\n)\s+at [A-Za-z0-9_.$]+\([^)]*:\d+\))"
    ),
    "internal_path": re.compile(
        r"(?i)(?:[A-Z]:\\(?:Users|inetpub|app|src)\\|/(?:var/www|srv/app|home/[^/]+/app)/)"
    ),
    "database_error": re.compile(
        r"(?i)(?:sqlstate|sqlite3\.(?:operational|programming)error|"
        r"psycopg(?:2)?\.errors|syntax error at or near)"
    ),
    "debug_output": re.compile(r"(?i)(?:werkzeug debugger|debug toolbar|django settings module)"),
    "credential_value": re.compile(
        r"(?i)(?:\bbearer\s+[A-Za-z0-9._~+/-]{8,}|\b(?:api[_-]?key|password|"
        r"client[_-]?secret)\s*[:=]\s*\S+)"
    ),
}


def _method_path(operation: dict[str, Any]) -> str:
    method = getattr(operation.get("method"), "value", operation.get("method", ""))
    return f"{str(method).upper()} {operation['path']}"


def _normalize_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    evidence_values: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for finding in findings:
        key = (finding["rule_id"], finding["component"])
        current = grouped.setdefault(key, finding.copy())
        for name, value in finding["evidence"].items():
            values = value if isinstance(value, list) else [str(value)]
            evidence_values[key][name].update(str(item) for item in values)
        if finding["severity"] == "medium":
            current["severity"] = "medium"
            current["basis"] = finding["basis"]

    normalized = []
    for key in sorted(grouped):
        finding = grouped[key]
        finding["evidence"] = {
            name: sorted(values) if len(values) != 1 else next(iter(values))
            for name, values in sorted(evidence_values[key].items())
        }
        vector = _CVSS_BY_SEVERITY[finding["severity"]]
        canonical, score, cvss_severity = calculate_cvss31_base_score(vector)
        fingerprint = json.dumps(
            [finding["rule_id"], finding["component"]],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        finding.update(
            {
                "finding_id": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:20],
                "cvss_vector": canonical,
                "cvss_score": score,
                "cvss_severity": cvss_severity,
            }
        )
        normalized.append(finding)
    return normalized


def assess_rest_fixture(
    openapi_document: str,
    document_format: InventoryDocumentFormat,
    fixture: RestAssessmentFixture,
) -> dict[str, Any]:
    """Assess bounded local metadata only; this function never performs network I/O."""
    _, _, operations = parse_openapi_fixture(openapi_document, document_format)
    findings: list[dict[str, Any]] = []

    def add(
        rule_id: str,
        title: str,
        severity: str,
        component: str,
        basis: str,
        evidence: dict[str, str | list[str]],
    ) -> None:
        findings.append(
            {
                "rule_id": rule_id,
                "title": title,
                "severity": severity,
                "component": component,
                "verification_status": "unverified",
                "basis": basis,
                "evidence": evidence,
            }
        )

    for operation in operations:
        component = _method_path(operation)
        if not operation["security_declared"]:
            add(
                "rest.openapi_auth_not_declared",
                "OpenAPI operation does not declare an authentication requirement",
                "low",
                component,
                "inferred",
                {"source": "openapi", "reason": "security requirement not declared"},
            )
        elif not operation["auth_required"]:
            add(
                "rest.openapi_operation_is_public",
                "OpenAPI operation is explicitly configured without authentication",
                "info",
                component,
                "inferred",
                {"source": "openapi", "reason": "empty security requirement"},
            )

    if fixture.response_headers is not None:
        present = set(fixture.response_headers)
        missing = [header for header in _SECURITY_HEADERS if header not in present]
        if fixture.tls is not None and fixture.tls.https_enforced is not True:
            missing = [header for header in missing if header != "strict-transport-security"]
        if missing:
            add(
                "rest.security_headers_missing",
                "Security headers are absent from the supplied response-header fixture",
                "low",
                "response_headers",
                "fixture_observation",
                {"missing_headers": missing, "source": "synthetic_fixture"},
            )

        disclosed = sorted(present.intersection({"server", "x-powered-by", "x-debug-token"}))
        if disclosed:
            add(
                "rest.technology_headers_disclosed",
                "Response fixture includes technology or debug-identifying headers",
                "low",
                "response_headers",
                "fixture_observation",
                {"header_names": disclosed, "source": "synthetic_fixture"},
            )

    cors = fixture.cors
    if cors is not None and "*" in cors.allow_origins:
        if cors.allow_credentials:
            add(
                "rest.cors_wildcard_with_credentials",
                "CORS fixture combines wildcard origins with credentials",
                "medium",
                "cors",
                "fixture_observation",
                {"allow_credentials": "true", "allow_origins": ["*"]},
            )
        else:
            add(
                "rest.cors_wildcard_origin",
                "CORS fixture allows requests from any origin",
                "low",
                "cors",
                "fixture_observation",
                {"allow_origins": ["*"], "allow_credentials": "false"},
            )

    tls = fixture.tls
    if tls is not None:
        if tls.https_enforced is False:
            add(
                "rest.tls_https_not_enforced",
                "TLS fixture does not enforce HTTPS",
                "medium",
                "tls",
                "fixture_observation",
                {"https_enforced": "false"},
            )
        elif tls.minimum_version in {"TLS1.0", "TLS1.1"}:
            add(
                "rest.tls_legacy_protocol",
                "TLS fixture permits a legacy protocol version",
                "medium",
                "tls",
                "fixture_observation",
                {"minimum_version": tls.minimum_version},
            )

    if fixture.rate_limiting is not None and not fixture.rate_limiting.configured:
        add(
            "rest.rate_limiting_not_configured",
            "Rate limiting is not declared in the supplied configuration fixture",
            "low",
            "rate_limiting",
            "fixture_observation",
            {"configured": "false"},
        )

    for response in fixture.error_responses:
        indicators = sorted(
            name
            for name, pattern in _DISCLOSURE_PATTERNS.items()
            if pattern.search(response.body)
        )
        if indicators:
            add(
                "rest.error_response_discloses_details",
                "Error response fixture contains diagnostic or sensitive-looking details",
                "medium",
                "error_responses",
                "fixture_observation",
                {
                    "status_code": str(response.status_code),
                    "indicators": indicators,
                    "source": "synthetic_fixture",
                },
            )

    normalized = _normalize_findings(findings)
    return {
        "assessment_mode": "static_fixture_only",
        "live_requests_made": False,
        "operation_count": len(operations),
        "findings": normalized,
    }
