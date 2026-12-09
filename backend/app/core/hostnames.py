"""Pure hostname normalization helpers for authorization and scope records."""

import ipaddress
import re

_ASCII_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_AMBIGUOUS_DOTS = {"\u3002", "\uff0e", "\uff61"}


def normalize_exact_hostname(value: str) -> str:
    """Return a canonical ASCII DNS hostname or raise ``ValueError``.

    This function is deliberately syntax-only: it does not resolve names or make
    network requests.
    """
    if not isinstance(value, str):
        raise ValueError("Hostname must be text.")
    hostname = value.strip()
    if (
        not hostname
        or any(char.isspace() for char in hostname)
        or any(char in hostname for char in (":", "/", "\\", "*", "@", "%", "?", "#"))
        or any(char in hostname for char in _AMBIGUOUS_DOTS)
    ):
        raise ValueError("Provide one exact hostname without scheme, path, wildcard, or port.")

    try:
        ipaddress.ip_address(hostname.strip("[]"))
    except ValueError:
        pass
    else:
        raise ValueError("IP literals are not accepted as hostnames.")

    try:
        ascii_hostname = hostname.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Hostname must contain valid IDN labels.") from exc

    labels = ascii_hostname.split(".")
    if (
        len(labels) < 2
        or len(ascii_hostname) > 253
        or any(not _ASCII_LABEL.fullmatch(label) for label in labels)
        or labels[-1].isdigit()
        or (len(labels) == 4 and all(label.isdigit() for label in labels))
    ):
        raise ValueError("Hostname must contain unambiguous DNS labels.")

    return ascii_hostname


def normalize_exact_hostnames(values: list[str], *, min_items: int = 0) -> list[str]:
    """Normalize an ordered hostname list and reject duplicate canonical entries."""
    if len(values) < min_items:
        raise ValueError(f"At least {min_items} hostname(s) are required.")
    normalized = [normalize_exact_hostname(value) for value in values]
    if len(normalized) != len(set(normalized)):
        raise ValueError("Hostname entries must be unique after normalization.")
    return normalized
