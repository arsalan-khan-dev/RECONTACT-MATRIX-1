"""Read-only capability catalog for registered assessment adapters."""

from pydantic import BaseModel


class AdapterManifestRead(BaseModel):
    adapter_id: str
    execution_mode: str
    display_name: str
    enabled: bool
    network_boundary: str
    capabilities: list[str]
    limitations: list[str]
