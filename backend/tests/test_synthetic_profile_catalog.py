"""Unit tests for immutable, fixture-only assessment profile contracts."""

import pytest
from pydantic import ValidationError

from app.models.finding import FindingOrigin
from app.schemas.synthetic_profiles import SyntheticAssessmentProfile
from app.services.synthetic_profile_catalog import list_profiles


def test_catalog_is_immutable_and_contains_only_synthetic_fixture_records() -> None:
    catalog = list_profiles()

    assert catalog.profiles
    for profile in catalog.profiles:
        assert profile.execution_mode == "fixture_only"
        assert profile.fixtures
        for fixture in profile.fixtures:
            assert fixture.origin == FindingOrigin.SYNTHETIC_FIXTURE
            with pytest.raises(ValidationError):
                fixture.title = "changed"


def test_profile_contract_rejects_operational_configuration() -> None:
    profile = list_profiles().profiles[0]
    profile_data = profile.model_dump()

    with pytest.raises(ValidationError):
        SyntheticAssessmentProfile.model_validate(
            {**profile_data, "target_url": "https://example.invalid"}
        )
    with pytest.raises(ValidationError):
        SyntheticAssessmentProfile.model_validate(
            {**profile_data, "execution_mode": "network_scan"}
        )
