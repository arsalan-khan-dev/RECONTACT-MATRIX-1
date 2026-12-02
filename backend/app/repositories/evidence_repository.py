"""Repository for synthetic FindingEvidence metadata persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finding_evidence import EvidenceType, FindingEvidence


class EvidenceRepository:
    """Encapsulates PostgreSQL operations for synthetic FindingEvidence metadata."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, evidence_id: UUID) -> FindingEvidence | None:
        """Fetch an evidence record by primary key."""
        return self.db.get(FindingEvidence, evidence_id)

    def get_by_finding_and_ref(
        self, finding_id: UUID, evidence_reference: str
    ) -> FindingEvidence | None:
        """Check whether an evidence_reference already exists for a finding."""
        stmt = select(FindingEvidence).where(
            FindingEvidence.finding_id == finding_id,
            FindingEvidence.evidence_reference == evidence_reference,
        )
        return self.db.scalar(stmt)

    def create(
        self,
        *,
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
