"""Repository for User persistence queries."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole


class UserRepository:
    """Encapsulates all database operations for the User model."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: UUID) -> User | None:
        """Fetch a user by primary key."""
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        """Fetch a user by normalized email address."""
        stmt = select(User).where(User.email == email.strip().lower())
        return self.db.scalar(stmt)

    def count_users(self) -> int:
        """Return total number of registered user rows."""
        stmt = select(func.count()).select_from(User)
        return int(self.db.scalar(stmt) or 0)

    def list_users(self, *, limit: int = 50, offset: int = 0) -> list[User]:
        """Return paginated users ordered by creation timestamp."""
        stmt = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        *,
        email: str,
        full_name: str,
        hashed_password: str,
        role: UserRole = UserRole.ANALYST,
        is_active: bool = True,
    ) -> User:
        """Persist a new User record and return it refreshed."""
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            hashed_password=hashed_password,
            role=role,
            is_active=is_active,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_last_login(self, user: User) -> User:
        """Record the timestamp of the user's most recent login."""
        user.last_login_at = datetime.now(UTC)
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
