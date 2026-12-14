"""Local-only ZAP and Nuclei scaffold contract tests."""

import asyncio
import json

import pytest

from app.services.assessment_adapters import ADAPTER_REGISTRY, adapter_catalog
from app.services.local_scanner_adapters import (
    LOCAL_SCANNER_FIXTURE_BASE_URL,
    LOCAL_SCANNER_FIXTURE_ID,
    SCANNER_MAX_FINDINGS,
    SCANNER_MAX_REPORT_BYTES,
    LocalScannerExecutionError,
    execute_local_scanner,
    normalize_nuclei_report,
    normalize_zap_report,
    scanner_spec,
)


def test_scanner_specs_are_fixed() -> None:
    zap = scanner_spec("zap")
    nuclei = scanner_spec("nuclei")

    assert zap.compose_service == "zap-local"
    assert nuclei.compose_service == "nuclei-local"
    assert zap.target_url == nuclei.target_url == LOCAL_SCANNER_FIXTURE_BASE_URL
    assert zap.scope_paths == nuclei.scope_paths == ("/web/config",)
    manifests = {item.adapter_id: item for item in adapter_catalog()}
    assert manifests["zap.local-fixture.v1"].enabled is False
    assert manifests["nuclei.local-fixture.v1"].enabled is False
    assert "zap.local-fixture.v1" not in ADAPTER_REGISTRY
    assert "nuclei.local-fixture.v1" not in ADAPTER_REGISTRY


def test_zap_report_normalization_is_bounded_and_omits_raw_evidence() -> None:
    report = {
        "site": [
            {
                "@name": LOCAL_SCANNER_FIXTURE_BASE_URL,
                "alerts": [
                    {
                        "pluginid": "10001",
                        "alert": "Missing response header",
                        "riskdesc": "High (Medium)",
                        "url": f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/web/config",
                        "evidence": "secret=do-not-copy",
                    }
                ],
            }
        ]
    }

    result = normalize_zap_report(json.dumps(report))

    assert result["adapter_id"] == "zap.local-fixture.v1"
    finding = result["observations"][0]
    assert finding["severity"] == "high"
    assert finding["affected_component"] == "/web/config"
    assert "secret" not in json.dumps(result)


def test_nuclei_report_normalization_and_scope_rejection() -> None:
    report = json.dumps(
        {
            "template-id": "local-fixture-header-check",
            "info": {"name": "Missing header", "severity": "info"},
            "matched-at": f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/web/config",
            "extracted-results": ["sensitive response text"],
        }
    )
    result = normalize_nuclei_report(report)

    assert result["adapter_id"] == "nuclei.local-fixture.v1"
    assert result["request_count"] == 1
    assert "sensitive response text" not in json.dumps(result)

    out_of_scope = report.replace(
        f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/web/config", "https://example.invalid/"
    )
    with pytest.raises(LocalScannerExecutionError, match="out-of-scope"):
        normalize_nuclei_report(out_of_scope)
    fixture_path_out_of_scope = report.replace(
        f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/web/config",
        f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/health",
    )
    with pytest.raises(LocalScannerExecutionError, match="out-of-scope"):
        normalize_nuclei_report(fixture_path_out_of_scope)


def test_scanner_normalizers_reject_oversized_and_unbounded_results() -> None:
    with pytest.raises(LocalScannerExecutionError, match="byte limit"):
        normalize_zap_report(b"x" * (SCANNER_MAX_REPORT_BYTES + 1))

    events = [
        json.dumps(
            {
                "template-id": str(index),
                "info": {"name": "test", "severity": "low"},
                "matched-at": f"{LOCAL_SCANNER_FIXTURE_BASE_URL}/web/config",
            }
        )
        for index in range(SCANNER_MAX_FINDINGS + 1)
    ]
    with pytest.raises(LocalScannerExecutionError, match="finding limit"):
        normalize_nuclei_report("\n".join(events))


def test_scanner_execution_checks_scope_and_never_takes_a_target() -> None:
    called = False

    async def runner(_spec, *, is_cancelled):
        nonlocal called
        called = True
        assert is_cancelled() is False
        return b'{"site":[]}'

    def reject_scope(_path: str) -> None:
        raise LocalScannerExecutionError("scope_authorization_denied", "blocked")

    with pytest.raises(LocalScannerExecutionError, match="blocked"):
        asyncio.run(
            execute_local_scanner(
                "zap",
                fixture_id=LOCAL_SCANNER_FIXTURE_ID,
                runner=runner,
                validate_scope=reject_scope,
                is_cancelled=lambda: False,
            )
        )
    assert called is False


def test_scanner_execution_honors_cancellation() -> None:
    checks = 0

    async def hanging_runner(_spec, *, is_cancelled):
        await asyncio.sleep(10)

    def cancelled() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 4

    with pytest.raises(LocalScannerExecutionError) as error:
        asyncio.run(
            execute_local_scanner(
                "zap",
                fixture_id=LOCAL_SCANNER_FIXTURE_ID,
                runner=hanging_runner,
                validate_scope=lambda _path: None,
                is_cancelled=cancelled,
            )
        )
    assert error.value.code == "cancelled"


def test_scanner_execution_timeout_and_error_handling(monkeypatch) -> None:
    import app.services.local_scanner_adapters as scanners

    monkeypatch.setitem(scanners._SCANNER_SPECS, "zap", ("zap-local", 0, ("/web/config",)))

    async def hanging_runner(_spec, *, is_cancelled):
        await asyncio.sleep(10)
        return b'{"site":[]}'

    with pytest.raises(LocalScannerExecutionError) as timeout:
        asyncio.run(
            execute_local_scanner(
                "zap",
                fixture_id=LOCAL_SCANNER_FIXTURE_ID,
                runner=hanging_runner,
                validate_scope=lambda _path: None,
                is_cancelled=lambda: False,
            )
        )
    assert timeout.value.code == "scanner_timeout"

    monkeypatch.setitem(scanners._SCANNER_SPECS, "zap", ("zap-local", 45, ("/web/config",)))

    async def broken_runner(_spec, *, is_cancelled):
        raise OSError("details not exposed")

    with pytest.raises(LocalScannerExecutionError) as failed:
        asyncio.run(
            execute_local_scanner(
                "zap",
                fixture_id=LOCAL_SCANNER_FIXTURE_ID,
                runner=broken_runner,
                validate_scope=lambda _path: None,
                is_cancelled=lambda: False,
            )
        )
    assert failed.value.code == "scanner_execution_failed"

