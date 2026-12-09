"""Strict CVSS v3.1 base-vector parser and deterministic scorer."""

from decimal import ROUND_CEILING, Decimal

_METRIC_ORDER = ("AV", "AC", "PR", "UI", "S", "C", "I", "A")
_VALUES = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "PR": {"N": (0.85, 0.85), "L": (0.62, 0.68), "H": (0.27, 0.50)},
    "UI": {"N": 0.85, "R": 0.62},
    "S": {"U": 0.0, "C": 1.0},
    "C": {"H": 0.56, "L": 0.22, "N": 0.0},
    "I": {"H": 0.56, "L": 0.22, "N": 0.0},
    "A": {"H": 0.56, "L": 0.22, "N": 0.0},
}


def parse_cvss31_base_vector(vector: str) -> tuple[str, dict[str, str]]:
    """Validate a complete base vector and return its canonical order."""
    parts = vector.strip().split("/")
    if not parts or parts[0] != "CVSS:3.1":
        raise ValueError("Only CVSS:3.1 base vectors are accepted.")
    metrics: dict[str, str] = {}
    for part in parts[1:]:
        pair = part.split(":", maxsplit=1)
        if len(pair) != 2 or pair[0] not in _VALUES or pair[0] in metrics:
            raise ValueError("CVSS vector contains an invalid or duplicate base metric.")
        name, value = pair
        if value not in _VALUES[name]:
            raise ValueError(f"Invalid CVSS v3.1 value for {name}.")
        metrics[name] = value
    if set(metrics) != set(_METRIC_ORDER):
        raise ValueError("CVSS vector must contain every v3.1 base metric exactly once.")
    canonical = "CVSS:3.1/" + "/".join(f"{key}:{metrics[key]}" for key in _METRIC_ORDER)
    return canonical, metrics


def _round_up(value: float) -> float:
    return float((Decimal(str(value)) * 10).quantize(Decimal("1"), rounding=ROUND_CEILING) / 10)


def calculate_cvss31_base_score(vector: str) -> tuple[str, float, str]:
    """Return canonical vector, CVSS v3.1 base score, and severity band."""
    canonical, m = parse_cvss31_base_vector(vector)
    scope_changed = m["S"] == "C"

    av = _VALUES["AV"][m["AV"]]
    ac = _VALUES["AC"][m["AC"]]
    pr_pair = _VALUES["PR"][m["PR"]]
    pr = pr_pair[1 if scope_changed else 0]
    ui = _VALUES["UI"][m["UI"]]
    c, i, a = (_VALUES[key][m[key]] for key in ("C", "I", "A"))

    isc = 1 - ((1 - c) * (1 - i) * (1 - a))
    if scope_changed:
        impact = 7.52 * (isc - 0.029) - 3.25 * ((isc - 0.02) ** 15)
    else:
        impact = 6.42 * isc
    exploitability = 8.22 * av * ac * pr * ui

    if impact <= 0:
        score = 0.0
    elif scope_changed:
        score = _round_up(min(1.08 * (impact + exploitability), 10))
    else:
        score = _round_up(min(impact + exploitability, 10))

    if score == 0:
        severity = "none"
    elif score <= 3.9:
        severity = "low"
    elif score <= 6.9:
        severity = "medium"
    elif score <= 8.9:
        severity = "high"
    else:
        severity = "critical"
    return canonical, score, severity
