"""Read-only catalog of the explicitly registered execution adapters."""

from fastapi import APIRouter

from app.schemas.assessment_adapters import AdapterManifestRead
from app.services.assessment_adapters import adapter_catalog

router = APIRouter(prefix="/assessment-adapters", tags=["Assessment adapters"])


@router.get("", response_model=list[AdapterManifestRead])
def list_assessment_adapters() -> list[AdapterManifestRead]:
    return [
        AdapterManifestRead(
            adapter_id=manifest.adapter_id,
            execution_mode=manifest.execution_mode,
            display_name=manifest.display_name,
            enabled=manifest.enabled,
            network_boundary=manifest.network_boundary,
            capabilities=list(manifest.capabilities),
            limitations=list(manifest.limitations),
        )
        for manifest in adapter_catalog()
    ]
