"""Fail-closed identity check for isolated test and acceptance runtimes."""

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import (
    ISOLATED_ACCEPTANCE_DATABASE_NAME,
    ISOLATED_TEST_DATABASE_NAME,
    get_settings,
)


def verify_database_identity() -> None:
    settings = get_settings()
    if settings.APP_ENV not in ("test", "acceptance"):
        return

    expected_name = (
        ISOLATED_TEST_DATABASE_NAME
        if settings.APP_ENV == "test"
        else ISOLATED_ACCEPTANCE_DATABASE_NAME
    )
    if settings.TEST_DATABASE_NAME != expected_name:
        raise RuntimeError("Isolated runtime database identity is not explicitly configured.")

    try:
        engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Unable to verify isolated database {expected_name!r}; refusing startup "
            f"({type(exc).__name__})."
        ) from None

    try:
        try:
            with engine.connect() as connection:
                actual_name = connection.scalar(text("SELECT current_database()"))
        except SQLAlchemyError as exc:
            raise RuntimeError(
                f"Unable to verify isolated database {expected_name!r}; refusing startup "
                f"({type(exc).__name__})."
            ) from None
    finally:
        engine.dispose()

    if actual_name != expected_name:
        raise RuntimeError(
            f"Connected database identity {actual_name!r} does not match "
            f"{expected_name!r}; refusing startup."
        )


if __name__ == "__main__":
    verify_database_identity()
