"""Disabled local-only ZAP and Nuclei adapter contracts and result normalizers."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

SCANNER_MAX_REPORT_BYTES = 1024 * 1024
SCANNER_MAX_FINDINGS = 100
SCANNER_MAX_FIELD_LENGTH = 512
ZAP_MAX_EXECUTION_SECONDS = 45
NUCLEI_MAX_EXECUTION_SECONDS = 20

LOCAL_SCANNER_FIXTURE_ID = "controlled_web_api_v1"
LOCAL_SCANNER_FIXTURE_BASE_URL = "http://controlled-fixture:8081"
_FIXTURE_HOST = "controlled-fixture"
_FIXTURE_PORT = 8081
_FIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json", "/health"})
_SCANNER_SPECS = {
    "zap": ("zap-local", ZAP_MAX_EXECUTION_SECONDS, ("/web/config",)),
    "nuclei": ("nuclei-local", NUCLEI_MAX_EXECUTION_SECONDS, ("/web/config",)),
}
_SEVERITIES = {"critical", "high", "medium", "low", "info"}
_SAFE_IDENTIFIER = re.compile(r"[^a-zA-Z0-9._:-]+")


class LocalScannerExecutionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class LocalScannerCancelled(LocalScannerExecutionError):
    def __init__(self) -> None:
        super().__init__("cancelled", "Local scanner execution was cancelled.")


@dataclass(frozen=True)
class LocalScannerSpec:
    scanner_id: str
    compose_service: str
    target_url: str
    timeout_seconds: int
    scope_paths: tuple[str, ...]
    max_report_bytes: int = SCANNER_MAX_REPORT_BYTES


class LocalScannerRunner(Protocol):
    async def __call__(
        self,
        spec: LocalScannerSpec,
        *,
        is_cancelled: Callable[[], bool],
    ) -> bytes: ...


def scanner_spec(scanner_id: str) -> LocalScannerSpec:
    try:
        service, timeout, paths = _SCANNER_SPECS[scanner_id]
    except KeyError as exc:
        raise LocalScannerExecutionError(
            "scanner_not_allowlisted", "The local scanner is not allowlisted."
        ) from exc
    return LocalScannerSpec(
        scanner_id=scanner_id,
        compose_service=service,
        target_url=LOCAL_SCANNER_FIXTURE_BASE_URL,
        timeout_seconds=timeout,
        scope_paths=paths,
    )


def normalize_zap_report(report: bytes | str) -> dict[str, object]:
    document = _parse_json_report(report)
    if not isinstance(document, dict) or not isinstance(document.get("site"), list):
        raise LocalScannerExecutionError(
            "scanner_result_invalid", "The ZAP report shape is invalid."
        )

    observations: list[dict[str, object]] = []
    for site in document["site"]:
        if not isinstance(site, dict):
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The ZAP site entry is invalid."
            )
        if site.get("@name") not in {
            LOCAL_SCANNER_FIXTURE_BASE_URL,
            f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/",
        }:
            raise LocalScannerExecutionError(
                "scope_authorization_denied", "The ZAP report contains an unexpected site."
            )
        alerts = site.get("alerts", [])
        if not isinstance(alerts, list):
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The ZAP alert collection is invalid."
            )
        for alert in alerts:
            if len(observations) >= SCANNER_MAX_FINDINGS:
                raise LocalScannerExecutionError(
                    "scanner_result_limit_exceeded", "The ZAP report exceeded its finding limit."
                )
            if not isinstance(alert, dict):
                raise LocalScannerExecutionError(
                    "scanner_result_invalid", "The ZAP alert entry is invalid."
                )
            path = _validate_fixture_url(alert.get("url"), allowed_paths=("/web/config",))
            observations.append(
                _observation(
                    scanner="zap",
                    source_id=alert.get("pluginid") or alert.get("alert"),
                    title=alert.get("alert"),
                    severity=_severity(alert.get("riskdesc")),
                    path=path,
                )
            )
    return _normalized_result("zap", observations)


def normalize_nuclei_report(report: bytes | str) -> dict[str, object]:
    raw = _bounded_bytes(report)
    observations: list[dict[str, object]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        if len(observations) >= SCANNER_MAX_FINDINGS:
            raise LocalScannerExecutionError(
                "scanner_result_limit_exceeded",
                "The Nuclei report exceeded its finding limit.",
            )
        try:
            event = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The Nuclei report contains invalid JSON."
            ) from exc
        if not isinstance(event, dict):
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The Nuclei event shape is invalid."
            )
        info = event.get("info")
        if not isinstance(info, dict):
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The Nuclei event metadata is invalid."
            )
        path = _validate_fixture_url(event.get("matched-at"), allowed_paths=("/web/config",))
        observations.append(
            _observation(
                scanner="nuclei",
                source_id=event.get("template-id"),
                title=info.get("name"),
                severity=_severity(info.get("severity")),
                path=path,
            )
        )
    return _normalized_result("nuclei", observations)


async def execute_local_scanner(
    scanner_id: str,
    *,
    fixture_id: str,
    runner: LocalScannerRunner,
    validate_scope: Callable[[str], None],
    is_cancelled: Callable[[], bool],
) -> dict[str, object]:
    """Run an injected, fixed-service runner; never accept a target from the caller."""
    if fixture_id != LOCAL_SCANNER_FIXTURE_ID:
        raise LocalScannerExecutionError(
            "fixture_not_allowed", "Local scanners accept only the built-in fixture."
        )
    spec = scanner_spec(scanner_id)
    if is_cancelled():
        raise LocalScannerCancelled()
    for path in spec.scope_paths:
        validate_scope(path)
    if is_cancelled():
        raise LocalScannerCancelled()

    task = asyncio.create_task(runner(spec, is_cancelled=is_cancelled))
    loop = asyncio.get_running_loop()
    deadline = loop.time() + spec.timeout_seconds
    try:
        while True:
            if is_cancelled():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                raise LocalScannerCancelled()
            remaining = deadline - loop.time()
            if remaining <= 0:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                raise LocalScannerExecutionError(
                    "scanner_timeout", "The local scanner exceeded its execution limit."
                )
            completed, _pending = await asyncio.wait(
                {task}, timeout=min(remaining, 0.1)
            )
            if completed:
                report = await task
                break
    except LocalScannerExecutionError:
        raise
    except asyncio.CancelledError:
        task.cancel()
        raise
    except Exception as exc:
        raise LocalScannerExecutionError(
            "scanner_execution_failed", "The local scanner execution failed."
        ) from exc

    if is_cancelled():
        raise LocalScannerCancelled()
    if not isinstance(report, bytes) or len(report) > spec.max_report_bytes:
        raise LocalScannerExecutionError(
            "scanner_result_limit_exceeded", "The local scanner report exceeded its limit."
        )
    if scanner_id == "zap":
        return normalize_zap_report(report)
    return normalize_nuclei_report(report)


def _parse_json_report(report: bytes | str) -> object:
    raw = _bounded_bytes(report)
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise LocalScannerExecutionError(
            "scanner_result_invalid", "The scanner report contains invalid JSON."
        ) from exc


def _bounded_bytes(report: bytes | str) -> bytes:
    if isinstance(report, str):
        try:
            raw = report.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise LocalScannerExecutionError(
                "scanner_result_invalid", "The scanner report encoding is invalid."
            ) from exc
    elif isinstance(report, bytes):
        raw = report
    else:
        raise LocalScannerExecutionError(
            "scanner_result_invalid", "The scanner report must be bytes or text."
        )
    if len(raw) > SCANNER_MAX_REPORT_BYTES:
        raise LocalScannerExecutionError(
            "scanner_result_limit_exceeded", "The scanner report exceeded its byte limit."
        )
    return raw


def _validate_fixture_url(value: object, *, allowed_paths: tuple[str, ...]) -> str:
    if not isinstance(value, str) or len(value) > SCANNER_MAX_FIELD_LENGTH:
        raise LocalScannerExecutionError(
            "scope_authorization_denied", "The scanner reported an invalid fixture URL."
        )
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise LocalScannerExecutionError(
            "scope_authorization_denied", "The scanner reported an invalid fixture URL."
        ) from exc
    if (
        parsed.scheme != "http"
        or parsed.hostname != _FIXTURE_HOST
        or port != _FIXTURE_PORT
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in _FIXTURE_PATHS
        or parsed.path not in allowed_paths
    ):
        raise LocalScannerExecutionError(
            "scope_authorization_denied", "The scanner report contains an out-of-scope URL."
        )
    return parsed.path


def _severity(value: object) -> str:
    if not isinstance(value, str):
        return "info"
    candidate = value.strip().casefold().split(" ", 1)[0]
    return candidate if candidate in _SEVERITIES else "info"


def _observation(
    *, scanner: str, source_id: object, title: object, severity: str, path: str
) -> dict[str, str]:
    identifier = _SAFE_IDENTIFIER.sub("-", _clean_field(source_id, default="unknown")).strip("-")
    identifier = identifier or "unknown"
    safe_title = _clean_field(title, default="Unspecified scanner observation")
    return {
        "source_record_id": f"{scanner}-{identifier}"[:SCANNER_MAX_FIELD_LENGTH],
        "title": safe_title,
        "severity": severity,
        "category": "security_configuration",
        "affected_component": path,
        "description": (
            f"{scanner.upper()} reported a configuration observation in the fixed local fixture. "
            "Raw response content and request parameters are omitted."
        ),
        "evidence_description": "Normalized metadata from a local-only scanner report.",
        "remediation_guidance": "Review the observation in the controlled fixture before use.",
    }


def _clean_field(value: object, *, default: str) -> str:
    if not isinstance(value, (str, int)):
        return default
    cleaned = " ".join(str(value).split())
    return cleaned[:SCANNER_MAX_FIELD_LENGTH] or default


def _normalized_result(scanner: str, observations: list[dict[str, str]]) -> dict[str, object]:
    return {
        "execution_mode": "controlled_local",
        "adapter_id": f"{scanner}.local-fixture.v1",
        "fixture_id": LOCAL_SCANNER_FIXTURE_ID,
        "provenance": "controlled_local_scanner_fixture",
        "network_interaction": True,
        "request_count": 1,
        "observations": observations,
    }
