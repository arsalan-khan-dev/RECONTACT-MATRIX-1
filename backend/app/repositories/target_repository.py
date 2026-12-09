"""Repository for Target persistence and queries."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.target import Target, TargetStatus, TargetType


class TargetRepository:
    """Encapsulates PostgreSQL operations for the Target model."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, target_id: UUID) -> Target | None:
        """Fetch a target by primary key."""
        return self.db.get(Target, target_id)

    def get_by_id_for_update(self, target_id: UUID) -> Target | None:
        """Fetch a target with a PostgreSQL row lock."""
        stmt = select(Target).where(Target.id == target_id).with_for_update()
        return self.db.scalar(stmt)

    def get_by_name_ci(self, name: str) -> Target | None:
        """Fetch a target by case-insensitive name match."""
        stmt = select(Target).where(func.lower(Target.name) == name.strip().lower())
        return self.db.scalar(stmt)

    def list_targets(
        self,
        *,
        status: TargetStatus | None = None,
        target_type: TargetType | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Target], int]:
        """Return filtered, paginated targets ordered newest-first."""
        filters = []
        if status is not None:
            filters.append(Target.status == status)
        if target_type is not None:
            filters.append(Target.target_type == target_type)
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Target.name.ilike(term), Target.lab_reference.ilike(term)))

        total_stmt = select(func.count()).select_from(Target).where(*filters)
        total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Target)
            .where(*filters)
            .order_by(Target.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(items_stmt).all())
        return items, total

    def create(
        self,
        *,
        name: str,
        description: str | None,
        target_type: TargetType,
        base_url: str,
        lab_reference: str,
        authorization_reference: str,
        authorization_confirmed: bool,
        created_by: UUID,
    ) -> Target:
        """Insert a new draft Target."""
        target = Target(
            name=name,
            description=description,
            target_type=target_type,
            base_url=base_url,
            lab_reference=lab_reference,
            authorization_reference=authorization_reference,
            authorization_confirmed=authorization_confirmed,
            status=TargetStatus.DRAFT,
            created_by=created_by,
        )
        self.db.add(target)
        self.db.flush()
        return target

    def save(self, target: Target) -> Target:
        """Flush updates on an existing Target."""
        self.db.add(target)
        self.db.flush()
        return target
