"""Repository for synthetic FindingEvidence metadata persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finding_evidence import EvidenceType, FindingEvidence


class EvidenceRepository:
    """Encapsulates PostgreSQL operations for synthetic FindingEvidence metadata."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(
        self,
        evidence_id: UUID,
        workspace_id: UUID | None = None,
    ) -> FindingEvidence | None:
        """Fetch an evidence record by primary key."""
        if workspace_id is None:
            return None
        stmt = select(FindingEvidence).where(
            FindingEvidence.id == evidence_id,
            FindingEvidence.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_finding_and_ref(
        self,
        finding_id: UUID,
        evidence_reference: str,
        workspace_id: UUID | None = None,
    ) -> FindingEvidence | None:
        """Check whether an evidence_reference already exists for a finding."""
        if workspace_id is None:
            return None
        stmt = select(FindingEvidence).where(
            FindingEvidence.finding_id == finding_id,
            FindingEvidence.evidence_reference == evidence_reference,
            FindingEvidence.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        workspace_id: UUID,
        finding_id: UUID,
        evidence_reference: str,
        evidence_type: EvidenceType,
        description: str,
        provenance: str,
        integrity_hash: str | None,
        created_by: UUID,
    ) -> FindingEvidence:
        """Insert a synthetic evidence metadata record."""
        item = FindingEvidence(
            workspace_id=workspace_id,
            finding_id=finding_id,
            evidence_reference=evidence_reference,
            evidence_type=evidence_type,
            description=description,
            provenance=provenance,
            integrity_hash=integrity_hash,
            created_by=created_by,
        )
        self.db.add(item)
        self.db.flush()
        return item

    def save(self, item: FindingEvidence) -> FindingEvidence:
        """Flush updates on an existing FindingEvidence record."""
        self.db.add(item)
        self.db.flush()
        return item

    def delete(self, item: FindingEvidence) -> None:
        """Delete a synthetic evidence metadata record."""
        self.db.delete(item)
        self.db.flush()
