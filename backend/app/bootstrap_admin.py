"""Explicit initial-administrator bootstrap command."""

import getpass
import sys

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.schemas.auth import InitialAdminBootstrapRequest
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService


def main() -> int:
    settings = get_settings()
    email = input("Initial administrator email: ").strip()
    full_name = input("Initial administrator full name: ").strip()
    password = getpass.getpass("Initial administrator password: ")

    payload = InitialAdminBootstrapRequest(
        email=email,
        full_name=full_name,
        password=password,
    )
    session = get_session_factory()()
    try:
        service = AuthService(session, settings, AuditService(session))
        service.bootstrap_initial_admin(payload)
        session.commit()
    except Exception as exc:
        session.rollback()
        print(f"Initial administrator bootstrap failed: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print("Initial administrator bootstrap completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
