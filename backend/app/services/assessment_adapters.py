"""Fixed, bounded adapters for controlled assessment execution."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import httpx

from app.core.exceptions import AppError
from app.models.synthetic_inventory import InventoryDocumentFormat
from app.services.assessment_check_engine import (
    run_openapi_metadata_checks,
    run_web_response_checks,
)
from app.services.authorized_config_contract import AUTHORIZED_CONFIG_ADAPTER_ID
from app.services.controlled_browser_crawler import (
    BrowserCrawlError,
    PlaywrightFixtureCrawler,
)
from app.services.inventory_parsers import InvalidInventoryDocument, parse_openapi_fixture

LOCAL_ADAPTER_ID = "controlled-local.metadata.v1"
LOCAL_FIXTURE_ID = "controlled_web_api_v1"
LOCAL_FIXTURE_SCOPE_IDENTIFIER = "controlled-fixture:8081"
LOCAL_FIXTURE_BASE_URL = "http://controlled-fixture:8081"
LOCAL_FIXTURE_PATHS = ("/web/config", "/api/openapi.json")
LOCAL_TASK_NAME = "controlled_local.run"
LOCAL_MAX_REQUESTS = 4
LOCAL_TOTAL_MAX_REQUESTS = 4
LOCAL_TIMEOUT_SECONDS = 1.0
LOCAL_MAX_RESPONSE_BYTES = 64 * 1024
LOCAL_MIN_REQUEST_INTERVAL_SECONDS = 1.0
SAFE_OPENAPI_PROBE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
AUTHORIZED_ADAPTER_ID = "authorized.architecture.unavailable.v1"
_PLAN_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")

EXECUTION_MODES = (
    "synthetic",
    "controlled_local",
    "authorized_architecture",
    "authorized_config",
    "authorized_live",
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
        "operation_schema_inventory",
        "authentication_metadata_presence",
        "access_control_response_metadata",
    ),
    limitations=(
        "Dispatched runs make at most two fixed GET requests to the built-in fixture.",
        "Browser crawling is not part of the dispatched controlled-local workflow.",
        "The two requests are paced to at most one per second.",
        "Authentication and access-control checks inspect OpenAPI metadata only; no credentials "
        "are replayed and protected operations are not requested.",
        "TLS configuration is not assessed because the fixture endpoint uses HTTP.",
        "Observations describe fixture configuration and are not confirmed vulnerabilities.",
    ),
)

LOCAL_ZAP_MANIFEST = AdapterManifest(
    adapter_id="zap.local-fixture.v1",
    execution_mode="controlled_local",
    display_name="OWASP ZAP Local Fixture (Scaffold)",
    enabled=False,
    network_boundary="Fixed local fixture only; scanner execution is not wired to run dispatch",
    capabilities=("passive_baseline", "bounded_result_normalization"),
    limitations=(
        "Scaffold only; requires the opt-in local-scanners Compose profile and an approved runner.",
        "Never accepts a caller-supplied target or enables public-target scanning.",
    ),
)

LOCAL_NUCLEI_MANIFEST = AdapterManifest(
    adapter_id="nuclei.local-fixture.v1",
    execution_mode="controlled_local",
    display_name="Nuclei Local Fixture (Scaffold)",
    enabled=False,
    network_boundary="Fixed local fixture only; scanner execution is not wired to run dispatch",
    capabilities=("fixed_local_template", "bounded_result_normalization"),
    limitations=(
        "Scaffold only; requires the opt-in local-scanners Compose profile and an approved runner.",
        "Never accepts a caller-supplied target or enables public-target scanning.",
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

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        *,
        browser_crawler: PlaywrightFixtureCrawler | None = None,
    ) -> None:
        self._transport = transport
        self._browser_crawler = browser_crawler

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
        last_request_at: float | None = None

        def validate_bounded_scope(path: str) -> None:
            nonlocal last_request_at
            if last_request_at is not None:
                remaining = LOCAL_MIN_REQUEST_INTERVAL_SECONDS - (
                    time.monotonic() - last_request_at
                )
                while remaining > 0:
                    if is_cancelled():
                        raise AdapterCancelled()
                    time.sleep(min(remaining, 0.1))
                    remaining = LOCAL_MIN_REQUEST_INTERVAL_SECONDS - (
                        time.monotonic() - last_request_at
                    )
            if is_cancelled():
                raise AdapterCancelled()
            validate_scope(path)
            last_request_at = time.monotonic()

        with self._build_client() as client:
            for path in LOCAL_FIXTURE_PATHS:
                if is_cancelled():
                    raise AdapterCancelled()
                validate_bounded_scope(path)
                responses[path] = self._request_bounded(
                    client,
                    "GET",
                    path,
                    require_status_200=True,
                )

        web_response = responses["/web/config"]
        headers = web_response.headers
        security_headers = self._security_headers_summary(headers)
        cookies = web_response.headers.get_list("set-cookie")
        cookie_attributes = self._cookie_attributes(cookies)
        method_configuration = self._method_configuration(headers.get("allow", ""))
        api_response = responses["/api/openapi.json"]
        try:
            api_document = api_response.json()
        except (ValueError, UnicodeDecodeError) as exc:
            raise AdapterExecutionError(
                "openapi_invalid", "The controlled API fixture returned invalid JSON."
            ) from exc
        operations = self._validate_openapi_fixture(api_document)
        endpoint_inventory = self._normalize_endpoint_inventory(operations)
        auth_metadata = self._authentication_metadata(endpoint_inventory)
        access_control_metadata = self._access_control_metadata(endpoint_inventory)
        max_probe_requests = (
            0
            if self._browser_crawler is not None
            else max(0, LOCAL_MAX_REQUESTS - len(responses))
        )
        openapi_runtime_probing = self._probe_openapi_operations(
            operations=operations,
            validate_bounded_scope=validate_bounded_scope,
            is_cancelled=is_cancelled,
            max_requests=max_probe_requests,
        )
        probed_methods = {
            str(item["method"]) for item in openapi_runtime_probing["probed_operations"]
        }
        method_configuration["methods_executed"] = sorted({"GET", *probed_methods})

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
        if auth_metadata["status"] == "not_declared":
            observations.append(
                self._observation(
                    source_record_id="api-auth-metadata",
                    title="Authentication scheme metadata not declared in local API fixture",
                    component="/api/openapi.json",
                    evidence=(
                        "The local OpenAPI metadata contains no security scheme declaration; "
                        "authentication behavior was not tested."
                    ),
                    remediation=(
                        "Document applicable authentication schemes in the API specification "
                        "and validate them through approved non-production tests."
                    ),
                    finding_type="api_auth_metadata_missing",
                    metadata_only=True,
                )
            )
        elif auth_metadata["status"] == "declared_unapplied":
            observations.append(
                self._observation(
                    source_record_id="api-auth-requirements",
                    title="Authentication requirements not assigned to API operations",
                    component="/api/openapi.json",
                    evidence=(
                        "Security schemes are declared, but no operation metadata requires one; "
                        "runtime authentication was not tested."
                    ),
                    remediation=(
                        "Review operation-level security declarations for endpoints that require "
                        "authentication."
                    ),
                    finding_type="api_auth_requirement_metadata_missing",
                    metadata_only=True,
                )
            )
        if access_control_metadata["status"] == "not_documented":
            observations.append(
                self._observation(
                    source_record_id="api-access-control-metadata",
                    title="Access-control response metadata not documented",
                    component="/api/openapi.json",
                    evidence=(
                        "No operation documents a 403 or 4XX response; authorization behavior "
                        "was not tested."
                    ),
                    remediation=(
                        "Document expected authorization-denial responses for protected "
                        "operations; this metadata check does not verify access enforcement."
                    ),
                    finding_type="api_access_control_metadata_missing",
                    metadata_only=True,
                )
            )

        existing_source_ids = {
            str(item["source_record_id"])
            for item in observations
            if isinstance(item, dict) and item.get("source_record_id")
        }
        shared_check_results = [
            *run_web_response_checks(web_response),
            *run_openapi_metadata_checks(
                api_document,
                affected_url=f"{LOCAL_FIXTURE_BASE_URL}/api/openapi.json",
            ),
        ]
        for check_result in shared_check_results:
            observation = check_result.as_observation()
            if str(observation["source_record_id"]) not in existing_source_ids:
                observations.append(observation)
                existing_source_ids.add(str(observation["source_record_id"]))
        for api_header_check in run_web_response_checks(api_response):
            observation = api_header_check.as_observation()
            observation["source_record_id"] = f"{observation['source_record_id']}-openapi"
            if str(observation["source_record_id"]) not in existing_source_ids:
                observations.append(observation)
                existing_source_ids.add(str(observation["source_record_id"]))

        browser_crawl: dict[str, object] | None = None
        if self._browser_crawler is not None:
            try:
                browser_crawl = self._browser_crawler.execute(
                    validate_scope=validate_bounded_scope,
                    is_cancelled=is_cancelled,
                )
            except BrowserCrawlError as exc:
                raise AdapterExecutionError(exc.code, str(exc)) from exc
            observations.extend(browser_crawl.pop("observations", []))
        observations = [self._normalize_observation(item) for item in observations]

        result = {
            "execution_mode": "controlled_local",
            "adapter_id": self.manifest.adapter_id,
            "fixture_id": fixture_id,
            "provenance": "controlled_local_fixture",
            "network_interaction": True,
            "network_boundary": self.manifest.network_boundary,
            "request_count": len(responses) + int(openapi_runtime_probing["requests_used"]),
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
                    "operation_count": len(operations),
                    "external_references_accepted": False,
                },
                "endpoint_inventory": endpoint_inventory,
                "openapi_runtime_probing": openapi_runtime_probing,
                "authentication_metadata": auth_metadata,
                "access_control_metadata": access_control_metadata,
                "redirects_followed": 0,
            },
            "observations": observations,
        }
        if browser_crawl is not None:
            total_requests = int(result["request_count"]) + int(browser_crawl["request_count"])
            if total_requests > LOCAL_TOTAL_MAX_REQUESTS:
                raise AdapterExecutionError(
                    "request_budget_exceeded",
                    "The controlled fixture request budget was exceeded.",
                )
            result["request_count"] = total_requests
            browser_crawl["complete_run_request_limit"] = LOCAL_TOTAL_MAX_REQUESTS
            browser_crawl["maximum_requests_per_second"] = (
                1 / LOCAL_MIN_REQUEST_INTERVAL_SECONDS
            )
            result["browser_crawl"] = browser_crawl
        return result

    def _build_client(self) -> httpx.Client:
        return httpx.Client(
            base_url=LOCAL_FIXTURE_BASE_URL,
            transport=self._transport,
            timeout=LOCAL_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
            max_redirects=0,
        )

    @staticmethod
    def _security_headers_summary(headers: httpx.Headers) -> dict[str, bool]:
        return {
            "content-security-policy": headers.get("content-security-policy") is not None,
            "x-content-type-options": headers.get("x-content-type-options") is not None,
            "referrer-policy": headers.get("referrer-policy") is not None,
            "permissions-policy": headers.get("permissions-policy") is not None,
        }

    @staticmethod
    def _request_bounded(
        client: httpx.Client,
        method: str,
        path: str,
        *,
        require_status_200: bool = True,
    ) -> httpx.Response:
        try:
            with client.stream(
                method,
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
                if require_status_200 and streamed.status_code != 200:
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
                return httpx.Response(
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

    def _probe_openapi_operations(
        self,
        *,
        operations: list[dict[str, object]],
        validate_bounded_scope: ScopeValidator,
        is_cancelled: CancellationCheck,
        max_requests: int,
    ) -> dict[str, object]:
        probed_operations: list[dict[str, object]] = []
        skipped_out_of_scope: list[dict[str, str]] = []
        unsupported_methods: list[dict[str, str]] = []
        budget_exhausted = False

        with self._build_client() as client:
            for operation in operations:
                if is_cancelled():
                    raise AdapterCancelled()
                method = str(operation["method"].value).upper()
                path = str(operation["path"])
                if method not in SAFE_OPENAPI_PROBE_METHODS:
                    unsupported_methods.append(
                        {
                            "method": method,
                            "path": path,
                            "reason": "unsafe_http_method",
                        }
                    )
                    continue
                if len(probed_operations) >= max_requests:
                    budget_exhausted = True
                    continue
                try:
                    validate_bounded_scope(path)
                except AdapterCancelled:
                    raise
                except (AppError, ValueError, PermissionError, AdapterExecutionError):
                    skipped_out_of_scope.append(
                        {
                            "method": method,
                            "path": path,
                            "reason": "out_of_scope",
                        }
                    )
                    continue
                if "{" in path or "}" in path:
                    skipped_out_of_scope.append(
                        {
                            "method": method,
                            "path": path,
                            "reason": "unresolved_path_parameters",
                        }
                    )
                    continue

                response = self._request_bounded(
                    client,
                    method,
                    path,
                    require_status_200=False,
                )
                probed_operations.append(
                    {
                        "method": method,
                        "path": path,
                        "status_code": response.status_code,
                        "content_type": response.headers.get("content-type"),
                        "allow": response.headers.get("allow"),
                        "security_headers": self._security_headers_summary(response.headers),
                    }
                )

        return {
            "probed_operations": probed_operations,
            "skipped_out_of_scope": skipped_out_of_scope,
            "unsupported_methods": unsupported_methods,
            "request_budget": max_requests,
            "requests_used": len(probed_operations),
            "budget_exhausted": budget_exhausted,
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
    def _validate_openapi_fixture(document: object) -> list[dict[str, object]]:
        if not isinstance(document, dict):
            raise AdapterExecutionError(
                "openapi_invalid",
                "The controlled API fixture returned an invalid OpenAPI document.",
            )
        if document.get("servers"):
            raise AdapterExecutionError(
                "openapi_external_destination_rejected",
                "Server destinations in the fixture OpenAPI document are not used.",
            )
        try:
            _, _, operations = parse_openapi_fixture(
                json.dumps(document, separators=(",", ":"), ensure_ascii=False),
                InventoryDocumentFormat.JSON,
            )
        except (InvalidInventoryDocument, TypeError, ValueError) as exc:
            raise AdapterExecutionError(
                "openapi_invalid", "The controlled API fixture has invalid metadata."
            ) from exc
        if len(operations) > 100:
            raise AdapterExecutionError(
                "openapi_limit_exceeded", "The fixture API inventory exceeded the operation limit."
            )
        return operations

    @staticmethod
    def _normalize_endpoint_inventory(
        operations: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        inventory: list[dict[str, object]] = []
        for operation in operations:
            security_requirements = operation["security_requirements"]
            schemes = operation["security_schemes"]
            inventory.append(
                {
                    "method": operation["method"].value,
                    "path": operation["path"],
                    "operation_id": operation["operation_id"],
                    "summary": operation["summary"],
                    "deprecated": operation["deprecated"],
                    "parameters": operation["parameters"],
                    "request_schemas": operation["request_schemas"],
                    "response_schemas": operation["response_schemas"],
                    "authentication": {
                        "declared": operation["security_declared"],
                        "required": operation["auth_required"],
                        "requirements": security_requirements,
                        "schemes": schemes,
                    },
                    "access_control": {
                        "documented_responses": operation["documented_auth_responses"],
                    },
                }
            )
        return inventory

    @staticmethod
    def _authentication_metadata(
        inventory: list[dict[str, object]],
    ) -> dict[str, object]:
        schemes: dict[str, str] = {}
        protected = 0
        declared_operations = 0
        for endpoint in inventory:
            authentication = endpoint["authentication"]
            if authentication["declared"]:
                declared_operations += 1
            if authentication["required"]:
                protected += 1
            for scheme in authentication["schemes"]:
                schemes[scheme["name"]] = scheme["type"]
        if not schemes:
            status = "not_declared"
        elif not protected:
            status = "declared_unapplied"
        else:
            status = "present"
        return {
            "status": status,
            "scheme_count": len(schemes),
            "declared_operation_count": declared_operations,
            "protected_operation_count": protected,
            "operation_count": len(inventory),
            "source": "openapi_metadata_only",
        }

    @staticmethod
    def _access_control_metadata(
        inventory: list[dict[str, object]],
    ) -> dict[str, object]:
        unauthorized = 0
        forbidden = 0
        for endpoint in inventory:
            codes = endpoint["access_control"]["documented_responses"]
            unauthorized += int("401" in codes)
            forbidden += int("403" in codes or "4XX" in codes)
        if forbidden:
            status = "documented"
        elif unauthorized:
            status = "partial"
        else:
            status = "not_documented"
        return {
            "status": status,
            "operations_documenting_401": unauthorized,
            "operations_documenting_403_or_4xx": forbidden,
            "source": "openapi_response_metadata_only",
        }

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
        finding_type: str = "security_configuration_metadata",
        metadata_only: bool = False,
    ) -> dict[str, object]:
        return {
            "source_record_id": source_record_id,
            "finding_type": finding_type,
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
            "evidence_kind": "openapi_metadata" if metadata_only else "response_metadata",
            "metadata_only": metadata_only,
            "remediation_guidance": remediation,
        }

    @staticmethod
    def _normalize_observation(value: object) -> dict[str, object]:
        if not isinstance(value, dict):
            raise AdapterExecutionError(
                "observation_invalid",
                "The controlled-local adapter returned an invalid observation.",
            )
        observation = dict(value)
        observation.setdefault("finding_type", "controlled_local_metadata_observation")
        observation.setdefault("evidence_kind", "fixture_response_metadata")
        observation["metadata_only"] = True
        return observation


LOCAL_ADAPTER = ControlledLocalAdapter()
ADAPTER_REGISTRY: dict[str, AssessmentAdapter] = {
    LOCAL_ADAPTER.manifest.adapter_id: LOCAL_ADAPTER,
}


def _register_live_adapter() -> None:
    from app.services.authorized_live_adapter import AuthorizedLiveAdapter

    live_adapter = AuthorizedLiveAdapter()
    ADAPTER_REGISTRY[live_adapter.manifest.adapter_id] = live_adapter  # type: ignore[assignment]


try:
    _register_live_adapter()
except ImportError:
    pass


def adapter_catalog() -> tuple[AdapterManifest, ...]:
    from app.services.authorized_live_adapter import LIVE_MANIFEST

    return (
        SYNTHETIC_MANIFEST,
        LOCAL_MANIFEST,
        LOCAL_ZAP_MANIFEST,
        LOCAL_NUCLEI_MANIFEST,
        AUTHORIZED_ARCHITECTURE_MANIFEST,
        AUTHORIZED_CONFIG_MANIFEST,
        LIVE_MANIFEST,
    )


def local_fixture_scope_identifier(fixture_id: str) -> str:
    if fixture_id != LOCAL_FIXTURE_ID:
        raise ValueError("The controlled-local fixture is not allowlisted.")
    return LOCAL_FIXTURE_SCOPE_IDENTIFIER


def controlled_local_run_payload(
    *,
    run_id: UUID,
    workspace_id: UUID,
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
        "workspace_id": str(workspace_id),
        "plan_hash": plan_hash,
        "fixture_id": fixture_id,
        "correlation_id": correlation_id,
        "attempt_number": attempt_number,
    }


def validate_controlled_local_run_payload(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict) or set(payload) != {
        "run_id",
        "workspace_id",
        "plan_hash",
        "fixture_id",
        "correlation_id",
        "attempt_number",
    }:
        raise ValueError("Controlled-local dispatch payload shape is invalid.")
    if not isinstance(payload["run_id"], str):
        raise ValueError("Controlled-local run ID is invalid.")
    UUID(payload["run_id"])
    if not isinstance(payload["workspace_id"], str):
        raise ValueError("Controlled-local workspace ID is invalid.")
    UUID(payload["workspace_id"])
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
