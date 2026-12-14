"""Mocked Gemini client tests; no live provider calls are made."""

import logging
import os
import re
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
import yaml
from google.genai.errors import APIError
from pydantic import SecretStr

from app.core.config import ISOLATED_TEST_DATABASE_NAME, Settings
from app.services.gemini_service import GeminiService, GeminiServiceError


def _settings(*keys: str, retries: int = 0, cooldown: int = 30) -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        JWT_SECRET_KEY="test-only-signing-key-that-is-over-32-characters-long",
        DATABASE_URL=(
            f"postgresql+psycopg://user:pass@localhost/{ISOLATED_TEST_DATABASE_NAME}"
        ),
        TEST_DATABASE_NAME=ISOLATED_TEST_DATABASE_NAME,
        GEMINI_API_KEYS=tuple(SecretStr(key) for key in keys),
        GEMINI_RETRY_ATTEMPTS=retries,
        GEMINI_KEY_COOLDOWN_SECONDS=cooldown,
    )


def _success() -> str:
    return (
        '{"summary":"Recorded finding summary","explanation":"Explanation from supplied data",'
        '"suggested_remediation":"Review the recorded control","severity_explanation":"'
        'Severity follows the stored finding","assessment_summary":"Assessment record summary"}'
    )


class MockResponse:
    def __init__(self, text: str) -> None:
        self.text = text


class MockAPIError(APIError):
    def __init__(
        self,
        code: int,
        message: str,
        retry_after: str | None = None,
    ) -> None:
        super().__init__(
            code,
            {"error": {"code": code, "message": message}},
            httpx.Response(
                code,
                headers={"Retry-After": retry_after} if retry_after else {},
            ),
        )


class MockModels:
    def __init__(self, responses: list[object]) -> None:
        self.responses = responses
        self.calls = 0
        self.kwargs: list[dict[str, object]] = []

    def generate_content(self, **kwargs: object) -> MockResponse:
        self.kwargs.append(kwargs)
        response = self.responses[min(self.calls, len(self.responses) - 1)]
        self.calls += 1
        if isinstance(response, Exception):
            raise response
        return MockResponse(str(response))


class MockClient:
    def __init__(self, responses: list[object]) -> None:
        self.models = MockModels(responses)


def _factory_for(
    clients: dict[str, MockClient],
    responses: dict[str, list[object]],
    used_keys: list[str] | None = None,
) -> Callable[[str, int], MockClient]:
    def create(api_key: str, _timeout: int) -> MockClient:
        if used_keys is not None:
            used_keys.append(api_key)
        if api_key not in clients:
            clients[api_key] = MockClient(responses[api_key])
        return clients[api_key]

    return create


def test_successful_response_is_validated_and_sources_are_separated() -> None:
    client = MockClient([_success()])
    service = GeminiService(
        _settings("test-key"),
        client_factory=lambda _key, _timeout: client,
    )

    result = service.generate({"finding": {"severity": "high"}})

    assert result["provider"] == "google-gemini"
    assert result["status"] == "completed"
    assert result["summary"] == "Recorded finding summary"
    assert result["source_records"] == {"finding": {"severity": "high"}}
    assert "not independently verified" in str(result["explanation_notice"])


def test_source_filter_removes_unapproved_context_and_prompt_is_advisory_only() -> None:
    client = MockClient([_success()])
    service = GeminiService(
        _settings("test-key"),
        client_factory=lambda _key, _timeout: client,
    )

    result = service.generate({
        "workspace_id": "workspace-1",
        "finding": {"title": "Stored title", "severity": "high"},
        "credentials": {"api_key": "do-not-send"},
        "authorization": {"approved": True},
        "assessment": {"name": "Stored assessment"},
    })

    assert result["source_records"]["finding"] == {
        "title": "Stored title",
        "severity": "high",
    }
    assert "credentials" not in result["source_records"]
    assert "authorization" not in result["source_records"]
    prompt = str(client.models.kwargs[0]["contents"])
    assert "Never authorize" in prompt
    assert "Never change scope" in prompt


def test_rate_limit_rotates_to_next_key() -> None:
    clients: dict[str, MockClient] = {}
    used: list[str] = []
    service = GeminiService(
        _settings("first-key", "second-key"),
        client_factory=_factory_for(
            clients,
            {
                "first-key": [MockAPIError(429, "per-key rate limit", "45")],
                "second-key": [_success()],
            },
            used,
        ),
    )

    assert service.generate({"finding": {}})["status"] == "completed"
    assert used == ["first-key", "second-key"]


def test_all_keys_exhausted_returns_retry_time() -> None:
    service = GeminiService(
        _settings("only-key", cooldown=30),
        client_factory=lambda _key, _timeout: MockClient(
            [MockAPIError(429, "per-key rate limit", "27")]
        ),
    )

    with pytest.raises(GeminiServiceError, match="27 seconds") as raised:
        service.generate({"finding": {}})
    assert raised.value.code == "gemini_keys_exhausted"


def test_cooldown_expiration_recovers_key() -> None:
    now = [100.0]
    client = MockClient([MockAPIError(429, "per-key rate limit", "5"), _success()])
    service = GeminiService(
        _settings("recovering-key", cooldown=30),
        client_factory=lambda _key, _timeout: client,
        clock=lambda: now[0],
        sleeper=lambda _delay: None,
    )

    with pytest.raises(GeminiServiceError):
        service.generate({"finding": {}})
    now[0] += 5

    assert service.generate({"finding": {}})["status"] == "completed"


def test_invalid_key_is_skipped_for_next_configured_key() -> None:
    clients: dict[str, MockClient] = {}
    used: list[str] = []
    service = GeminiService(
        _settings("invalid-key", "working-key"),
        client_factory=_factory_for(
            clients,
            {
                "invalid-key": [MockAPIError(400, "API key not valid")],
                "working-key": [_success()],
            },
            used,
        ),
    )

    assert service.generate({"finding": {}})["status"] == "completed"
    assert used == ["invalid-key", "working-key"]


def test_network_timeout_retries_and_returns_controlled_error() -> None:
    timeouts = [httpx.TimeoutException("connection timed out")]
    client = MockClient(timeouts)
    waits: list[float] = []
    service = GeminiService(
        _settings("timeout-key", retries=1),
        client_factory=lambda _key, _timeout: client,
        sleeper=waits.append,
    )

    with pytest.raises(GeminiServiceError, match="temporarily unavailable"):
        service.generate({"finding": {}})
    assert client.models.calls == 2
    assert waits == [0.25]


@pytest.mark.parametrize("status_code", [500, 503, 504])
def test_temporary_provider_failure_retries_without_rotating_key(status_code: int) -> None:
    client = MockClient([MockAPIError(status_code, "provider unavailable"), _success()])
    used: list[str] = []
    service = GeminiService(
        _settings("one-key", "another-key", retries=1),
        client_factory=lambda key, _timeout: (used.append(key) or client),
        sleeper=lambda _delay: None,
    )

    assert service.generate({"finding": {}})["status"] == "completed"
    assert used == ["one-key"]
    assert client.models.calls == 2


@pytest.mark.parametrize(
    "message",
    ["RESOURCE_EXHAUSTED: project quota exceeded", "Too Many Requests"],
)
def test_shared_or_ambiguous_quota_does_not_try_other_keys(message: str) -> None:
    clients: dict[str, MockClient] = {}
    used: list[str] = []
    service = GeminiService(
        _settings("key-a", "key-b"),
        client_factory=_factory_for(
            clients,
            {
                "key-a": [MockAPIError(429, message, "60")],
                "key-b": [_success()],
            },
            used,
        ),
    )

    with pytest.raises(GeminiServiceError) as raised:
        service.generate({"finding": {}})
    assert raised.value.code == "gemini_shared_quota_exhausted"
    assert used == ["key-a"]


def test_malformed_provider_response_is_rejected() -> None:
    service = GeminiService(
        _settings("test-key"),
        client_factory=lambda _key, _timeout: MockClient(['{"summary":"missing fields"}']),
    )

    with pytest.raises(GeminiServiceError) as raised:
        service.generate({"finding": {}})
    assert raised.value.code == "gemini_malformed_response"
    assert raised.value.status_code == 502


def test_missing_configuration_is_controlled() -> None:
    service = GeminiService(
        _settings(),
        client_factory=lambda _key, _timeout: pytest.fail("client must not be constructed"),
    )

    with pytest.raises(GeminiServiceError) as raised:
        service.generate({"finding": {}})
    assert raised.value.code == "gemini_not_configured"


def test_numbered_dotenv_keys_are_loaded_without_a_fixed_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in list(os.environ):
        if re.fullmatch(r"GEMINI_API_KEY_\d+", name):
            monkeypatch.delenv(name)
    env_file = tmp_path / "gemini.env"
    env_file.write_text(
        "GEMINI_API_KEY_12=placeholder-twelve\n"
        "GEMINI_API_KEY_2=placeholder-two\n"
        "GEMINI_MODEL=gemini-test-model\n",
        encoding="utf-8",
    )

    settings = Settings(
        _env_file=env_file,
        APP_ENV="test",
        JWT_SECRET_KEY="test-only-signing-key-that-is-over-32-characters-long",
        DATABASE_URL=(
            f"postgresql+psycopg://user:pass@localhost/{ISOLATED_TEST_DATABASE_NAME}"
        ),
        TEST_DATABASE_NAME=ISOLATED_TEST_DATABASE_NAME,
    )

    assert [key.get_secret_value() for key in settings.GEMINI_API_KEYS] == [
        "placeholder-two",
        "placeholder-twelve",
    ]
    assert settings.GEMINI_MODEL == "gemini-test-model"
    assert "placeholder-two" not in repr(settings.GEMINI_API_KEYS)


def test_api_keys_are_not_in_logs_or_result(caplog: pytest.LogCaptureFixture) -> None:
    first_key = "private-gemini-key-one"
    second_key = "private-gemini-key-two"
    clients: dict[str, MockClient] = {}
    service = GeminiService(
        _settings(first_key, second_key),
        client_factory=_factory_for(
            clients,
            {
                first_key: [MockAPIError(403, f"invalid credential {first_key}")],
                second_key: [_success()],
            },
        ),
    )
    caplog.set_level(logging.WARNING)

    result = service.generate({"finding": {"severity": "medium"}})

    assert first_key not in caplog.text
    assert second_key not in caplog.text
    assert first_key not in str(result)
    assert second_key not in str(result)


def test_compose_keeps_gemini_configuration_out_of_frontend_and_database_containers() -> None:
    repository = Path(__file__).resolve().parents[2]
    for filename, frontend_name, database_name in (
        ("docker-compose.yml", "frontend", "postgres"),
        ("docker-compose.prod.yml", "frontend", "postgres"),
        ("docker-compose.acceptance.yml", "acceptance-frontend", None),
    ):
        compose_path = repository / "deploy" / filename
        configuration = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
        frontend = configuration["services"][frontend_name]
        assert "env_file" not in frontend
        assert set(frontend.get("environment", {})) <= {"VITE_API_BASE_URL"}
        if database_name is not None:
            database = configuration["services"][database_name]
            assert "env_file" not in database
            assert set(database.get("environment", {})) <= {
                "POSTGRES_DB",
                "POSTGRES_USER",
                "POSTGRES_PASSWORD",
            }


def test_gemini_assistance_routes_are_registered() -> None:
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/findings/{finding_id}/gemini-assistance" in paths
    assert "/api/v1/assessments/{assessment_id}/gemini-summary" in paths


def test_retry_after_zero_is_preserved() -> None:
    error = MockAPIError(429, "rate limited", "0")

    assert GeminiService._retry_after_seconds(error) == 0


def test_403_invalid_key_is_not_shared_quota() -> None:
    clients: dict[str, MockClient] = {}
    used: list[str] = []
    service = GeminiService(
        _settings("invalid-key", "working-key"),
        client_factory=_factory_for(
            clients,
            {
                "invalid-key": [MockAPIError(403, "billing is disabled for this project")],
                "working-key": [_success()],
            },
            used,
        ),
    )

    assert service.generate({"finding": {}})["status"] == "completed"
    assert used == ["invalid-key", "working-key"]
