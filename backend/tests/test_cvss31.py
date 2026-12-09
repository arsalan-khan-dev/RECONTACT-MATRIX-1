import pytest

from app.services.cvss31 import calculate_cvss31_base_score, parse_cvss31_base_vector


def test_cvss31_known_base_vector_and_canonical_order() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"

    canonical, score, severity = calculate_cvss31_base_score(vector)

    assert canonical == vector
    assert score == 9.8
    assert severity == "critical"


def test_cvss31_changed_scope_known_base_vector() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H"

    _, score, severity = calculate_cvss31_base_score(vector)

    assert score == 10.0
    assert severity == "critical"


def test_cvss31_known_high_vector() -> None:
    vector = "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H"

    _, score, severity = calculate_cvss31_base_score(vector)

    assert score == 8.8
    assert severity == "high"


@pytest.mark.parametrize(
    "vector",
    [
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H",
        "CVSS:3.1/AV:N/AV:L/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:Z",
        "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
    ],
)
def test_cvss31_rejects_incomplete_duplicate_invalid_and_wrong_version(vector: str) -> None:
    with pytest.raises(ValueError):
        parse_cvss31_base_vector(vector)
