"""Fixed, bounded adapters for controlled assessment execution."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import httpx

from app.services.authorized_config_contract import AUTHORIZED_CONFIG_ADAPTER_ID

LOCAL_ADAPTER_ID = "controlled-local.metadata.v1"
LOCAL_FIXTURE_ID = "controlled_web_api_v1"
LOCAL_FIXTURE_SCOPE_IDENTIFIER = "controlled-fixture:8081"
LOCAL_FIXTURE_BASE_URL = "http://controlled-fixture:8081"
LOCAL_FIXTURE_PATHS = ("/web/config", "/api/openapi.json")
LOCAL_TASK_NAME = "controlled_local.run"
LOCAL_MAX_REQUESTS = 2
LOCAL_TIMEOUT_SECONDS = 2.0
LOCAL_MAX_RESPONSE_BYTES = 64 * 1024
AUTHORIZED_ADAPTER_ID = "authorized.architecture.unavailable.v1"
_PLAN_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")

EXECUTION_MODES = (
    "synthetic",
    "controlled_local",
    "authorized_architecture",
    "authorized_config",
)


@dataclass(frozen=True)
class AdapterManifest:
    adapter_id: str
    execution_mode: str
    display_name: str
    enabled: bool
    network_boundary: str
    capabilities: tuple[str, ...]
    limitations: tuple[str, ...]


SYNTHETIC_MANIFEST = AdapterManifest(
    adapter_id="synthetic.fixture.v1",
    execution_mode="synthetic",
    display_name="Synthetic Assessment",
    enabled=True,
    network_boundary="No network access",
    capabilities=("synthetic_findings", "synthetic_evidence"),
    limitations=("Uses only the existing deterministic synthetic assessment profile.",),
)

LOCAL_MANIFEST = AdapterManifest(
    adapter_id=LOCAL_ADAPTER_ID,
    execution_mode="controlled_local",
    display_name="Controlled Local Fixture",
    enabled=True,
    network_boundary="Fixed internal fixture service only; no external destinations",
    capabilities=(
        "http_response_metadata",
        "security_headers",
        "cookie_attributes",
        "openapi_validation",
        "endpoint_inventory",
    ),
    limitations=(
        "Uses fixed GET requests to the built-in local fixture only.",
        "TLS configuration is not assessed because the fixture endpoint uses HTTP.",
        "Observations describe fixture configuration and are not confirmed vulnerabilities.",
    ),
)

AUTHORIZED_ARCHITECTURE_MANIFEST = AdapterManifest(
    adapter_id=AUTHORIZED_ADAPTER_ID,
    execution_mode="authorized_architecture",
    display_name="Authorized Assessment Architecture",
    enabled=False,
    network_boundary="No target execution is enabled",
    capabilities=("authorization_records", "scope_validation", "review_workflow"),
    limitations=(
        "Governance and adapter integration points only; external target execution is disabled.",
    ),
)

AUTHORIZED_CONFIG_MANIFEST = AdapterManifest(
    adapter_id=AUTHORIZED_CONFIG_ADAPTER_ID,
    execution_mode="authorized_config",
    display_name="Authorized HTTPS Configuration",
    enabled=True,
    network_boundary=(
        "One fixed GET to the approved HTTPS homepage; public destinations only; "
        "redirects and other hosts are rejected"
    ),
    capabilities=(
        "https_availability",
        "tls_certificate_metadata",
        "security_header_presence",
        "cookie_security_attributes",
    ),
    limitations=(
        "No crawling, endpoint discovery, authentication, form submission, or state changes.",
        "Configuration observations do not establish exploitability.",
        "The default worker's internal-only network cannot reach external targets.",
    ),
)


class AdapterExecutionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class AdapterCancelled(AdapterExecutionError):
    def __init__(self) -> None:
        super().__init__("cancelled", "Controlled-local execution was cancelled.")


class ScopeValidator(Protocol):
    def __call__(self, path: str) -> None: ...


class CancellationCheck(Protocol):
    def __call__(self) -> bool: ...


class AssessmentAdapter(Protocol):
    manifest: AdapterManifest

    def execute(
        self,
        *,
        fixture_id: str,
        validate_scope: ScopeValidator,
        is_cancelled: CancellationCheck,
    ) -> dict[str, object]: ...


class ControlledLocalAdapter:
    manifest = LOCAL_MANIFEST

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def execute(
        self,
        *,
        fixture_id: str,
        validate_scope: ScopeValidator,
        is_cancelled: CancellationCheck,
    ) -> dict[str, object]:
        if fixture_id != LOCAL_FIXTURE_ID:
            raise AdapterExecutionError(
                "fixture_not_allowed", "The local fixture is not allowlisted."
            )
        if len(LOCAL_FIXTURE_PATHS) > LOCAL_MAX_REQUESTS:
            raise AdapterExecutionError(
                "request_budget_exceeded", "The controlled fixture request budget is invalid."
            )

        responses: dict[str, httpx.Response] = {}
        with httpx.Client(
            base_url=LOCAL_FIXTURE_BASE_URL,
            transport=self._transport,
            timeout=LOCAL_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
            max_redirects=0,
        ) as client:
            for path in LOCAL_FIXTURE_PATHS:
                if is_cancelled():
                    raise AdapterCancelled()
                validate_scope(path)
                try:
                    with client.stream(
                        "GET",
                        path,
                        headers={"Accept": "application/json, text/html"},
                    ) as streamed:
                        if streamed.is_redirect:
                            raise AdapterExecutionError(
                                "redirect_rejected",
                                "Redirects are not allowed for controlled fixtures.",
                            )
                        if (
                            streamed.url.scheme != "http"
                            or streamed.url.host != "controlled-fixture"
                            or streamed.url.port != 8081
                        ):
                            raise AdapterExecutionError(
                                "destination_rejected",
                                "The response destination is not the fixed fixture.",
                            )
                        if streamed.status_code != 200:
                            raise AdapterExecutionError(
                                "fixture_response_invalid",
                                "The controlled fixture returned an unexpected response status.",
                            )
                        chunks: list[bytes] = []
                        response_size = 0
                        for chunk in streamed.iter_bytes():
                            response_size += len(chunk)
                            if response_size > LOCAL_MAX_RESPONSE_BYTES:
                                raise AdapterExecutionError(
                                    "response_too_large",
                                    "The controlled fixture response exceeded its limit.",
                                )
                            chunks.append(chunk)
                        response = httpx.Response(
                            streamed.status_code,
                            headers=streamed.headers,
                            content=b"".join(chunks),
                            request=streamed.request,
                        )
                except httpx.TimeoutException as exc:
                    raise AdapterExecutionError(
                        "fixture_timeout", "The controlled fixture exceeded the request timeout."
                    ) from exc
                except httpx.RequestError as exc:
                    raise AdapterExecutionError(
                        "fixture_unavailable", "The controlled fixture could not be reached."
                    ) from exc
                responses[path] = response

        web_response = responses["/web/config"]
        headers = web_response.headers
        security_headers = {
            "content-security-policy": headers.get("content-security-policy") is not None,
            "x-content-type-options": headers.get("x-content-type-options") is not None,
            "referrer-policy": headers.get("referrer-policy") is not None,
            "permissions-policy": headers.get("permissions-policy") is not None,
        }
        cookies = web_response.headers.get_list("set-cookie")
        cookie_attributes = self._cookie_attributes(cookies)
        method_configuration = self._method_configuration(headers.get("allow", ""))
        api_response = responses["/api/openapi.json"]
        api_document = api_response.json()
        operations = self._validate_openapi_fixture(api_document)

        observations: list[dict[str, object]] = []
        for header_name, present in security_headers.items():
            if not present:
                observations.append(
                    self._observation(
                        source_record_id=f"missing-{header_name}",
                        title=f"Missing {header_name} in controlled local fixture",
                        component="/web/config",
                        evidence=f"The fixed fixture response did not include {header_name}.",
                        remediation=(
                            f"Configure {header_name} when serving equivalent "
                            "production content."
                        ),
                    )
                )
        if cookie_attributes and not all(
            cookie_attributes[0][name] for name in ("secure", "httponly", "samesite")
        ):
            observations.append(
                self._observation(
                    source_record_id="cookie-security-attributes",
                    title="Cookie security attributes missing in controlled local fixture",
                    component="/web/config",
                    evidence=(
                        "The fixture cookie was inspected for Secure, HttpOnly, and SameSite "
                        "attributes; one or more attributes were absent."
                    ),
                    remediation=(
                        "Set Secure, HttpOnly, and an appropriate SameSite value for "
                        "session cookies served over HTTPS."
                    ),
                )
            )

        return {
            "execution_mode": "controlled_local",
            "adapter_id": self.manifest.adapter_id,
            "fixture_id": fixture_id,
            "provenance": "controlled_local_fixture",
            "network_interaction": True,
            "network_boundary": self.manifest.network_boundary,
            "request_count": len(responses),
            "checks": {
                "https_enforcement": {
                    "status": "not_assessed",
                    "reason": "The controlled fixture uses HTTP and provides no TLS endpoint.",
                },
                "tls_certificate": {"status": "not_assessed"},
                "hsts": {
                    "status": "not_applicable",
                    "reason": "HSTS cannot be evaluated from the fixture's HTTP response.",
                },
                "security_headers": security_headers,
                "cookie_attributes": cookie_attributes,
                "safe_http_methods": method_configuration,
                "openapi": {
                    "valid": True,
                    "operation_count": operations,
                    "external_references_accepted": False,
                },
                "redirects_followed": 0,
            },
            "observations": observations,
        }

    @staticmethod
    def _cookie_attributes(cookies: list[str]) -> list[dict[str, bool]]:
        result: list[dict[str, bool]] = []
        for cookie in cookies:
            parts = [part.strip() for part in cookie.split(";")]
            attributes = {part.partition("=")[0].casefold() for part in parts[1:] if part}
            result.append(
                {
                    "secure": "secure" in attributes,
                    "httponly": "httponly" in attributes,
                    "samesite": "samesite" in attributes,
                }
            )
        return result

    @staticmethod
    def _method_configuration(value: str) -> dict[str, object]:
        safe_methods = {"GET", "HEAD", "OPTIONS"}
        advertised = sorted(
            {method.strip().upper() for method in value.split(",") if method.strip()}
        )
        return {
            "advertised": advertised,
            "safe_advertised": [method for method in advertised if method in safe_methods],
            "other_methods_advertised": [
                method for method in advertised if method not in safe_methods
            ],
            "methods_executed": ["GET"],
        }

    @staticmethod
    def _validate_openapi_fixture(document: object) -> int:
        if not isinstance(document, dict) or document.get("openapi") not in {"3.0.0", "3.1.0"}:
            raise AdapterExecutionError(
                "openapi_invalid",
                "The controlled API fixture returned an invalid OpenAPI document.",
            )
        if document.get("servers"):
            raise AdapterExecutionError(
                "openapi_external_destination_rejected",
                "Server destinations in the fixture OpenAPI document are not used.",
            )
        paths = document.get("paths")
        if not isinstance(paths, dict) or any(
            not str(path).startswith("/")
            or str(path).startswith("//")
            or ".." in str(path).split("/")
            for path in paths
        ):
            raise AdapterExecutionError(
                "openapi_invalid", "The controlled API fixture has an invalid endpoint inventory."
            )
        operations = 0
        for path_item in paths.values():
            if not isinstance(path_item, dict):
                raise AdapterExecutionError(
                    "openapi_invalid", "The controlled API fixture has an invalid endpoint entry."
                )
            if ControlledLocalAdapter._contains_external_reference(path_item):
                raise AdapterExecutionError(
                    "openapi_external_reference_rejected",
                    "External OpenAPI references are not accepted.",
                )
            operations += sum(
                1
                for method, operation in path_item.items()
                if method.casefold() in {"get", "head", "options", "post", "put", "patch", "delete"}
                and isinstance(operation, dict)
            )
        if operations > 100:
            raise AdapterExecutionError(
                "openapi_limit_exceeded", "The fixture API inventory exceeded the operation limit."
            )
        return operations

    @staticmethod
    def _contains_external_reference(value: object) -> bool:
        if isinstance(value, dict):
            reference = value.get("$ref")
            if isinstance(reference, str) and not reference.startswith("#/"):
                return True
            return any(
                ControlledLocalAdapter._contains_external_reference(item) for item in value.values()
            )
        if isinstance(value, list):
            return any(ControlledLocalAdapter._contains_external_reference(item) for item in value)
        return False

    @staticmethod
    def _observation(
        *,
        source_record_id: str,
        title: str,
        component: str,
        evidence: str,
        remediation: str,
    ) -> dict[str, object]:
        return {
            "source_record_id": source_record_id,
            "title": title,
            "description": (
                "This is a low-confidence configuration observation from the built-in "
                "controlled-local fixture, not a confirmed vulnerability."
            ),
            "severity": "info",
            "category": "security_configuration",
            "affected_component": component,
            "confidence": "tentative",
            "confidence_basis": "Observed directly in the fixed local fixture response.",
            "evidence_reference": f"controlled-local-{source_record_id}",
            "evidence_description": evidence,
            "remediation_guidance": remediation,
        }


LOCAL_ADAPTER = ControlledLocalAdapter()
ADAPTER_REGISTRY: dict[str, AssessmentAdapter] = {
    LOCAL_ADAPTER.manifest.adapter_id: LOCAL_ADAPTER,
}


def adapter_catalog() -> tuple[AdapterManifest, ...]:
    return (
        SYNTHETIC_MANIFEST,
        LOCAL_MANIFEST,
        AUTHORIZED_ARCHITECTURE_MANIFEST,
        AUTHORIZED_CONFIG_MANIFEST,
    )


def local_fixture_scope_identifier(fixture_id: str) -> str:
    if fixture_id != LOCAL_FIXTURE_ID:
        raise ValueError("The controlled-local fixture is not allowlisted.")
    return LOCAL_FIXTURE_SCOPE_IDENTIFIER


def controlled_local_run_payload(
    *,
    run_id: UUID,
    plan_hash: str,
    fixture_id: str,
    correlation_id: str,
    attempt_number: int,
) -> dict[str, object]:
    if fixture_id != LOCAL_FIXTURE_ID or not _PLAN_HASH_PATTERN.fullmatch(plan_hash):
        raise ValueError("Controlled-local dispatch plan is not allowlisted.")
    if not 1 <= attempt_number <= 5 or not 8 <= len(correlation_id) <= 64:
        raise ValueError("Controlled-local dispatch metadata is outside its bounds.")
    return {
        "run_id": str(run_id),
        "plan_hash": plan_hash,
        "fixture_id": fixture_id,
        "correlation_id": correlation_id,
        "attempt_number": attempt_number,
    }


def validate_controlled_local_run_payload(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict) or set(payload) != {
        "run_id",
        "plan_hash",
        "fixture_id",
        "correlation_id",
        "attempt_number",
    }:
        raise ValueError("Controlled-local dispatch payload shape is invalid.")
    if not isinstance(payload["run_id"], str):
        raise ValueError("Controlled-local run ID is invalid.")
    UUID(payload["run_id"])
    if not isinstance(payload["plan_hash"], str) or not _PLAN_HASH_PATTERN.fullmatch(
        payload["plan_hash"]
    ):
        raise ValueError("Controlled-local plan hash is invalid.")
    if payload["fixture_id"] != LOCAL_FIXTURE_ID:
        raise ValueError("Controlled-local fixture is not allowlisted.")
    if (
        not isinstance(payload["correlation_id"], str)
        or not 8 <= len(payload["correlation_id"]) <= 64
    ):
        raise ValueError("Controlled-local correlation ID is invalid.")
    if (
        not isinstance(payload["attempt_number"], int)
        or isinstance(payload["attempt_number"], bool)
        or not 1 <= payload["attempt_number"] <= 5
    ):
        raise ValueError("Controlled-local attempt number is invalid.")
    return payload
