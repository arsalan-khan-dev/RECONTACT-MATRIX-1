"""Fail-closed AES-256-GCM storage and audited use of target authentication material."""

import base64
import json
import secrets
from datetime import UTC, datetime
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, NotFoundError, ServiceUnavailableError
from app.models.audit_log import AuditOutcome
from app.models.target import Target, TargetStatus
from app.models.target_credential import TargetCredential
from app.models.user import User, UserRole
from app.schemas.target_credential import (
    DecryptedTargetCredential,
    TargetCredentialStatusRead,
    TargetCredentialWrite,
)
from app.services.audit_service import AuditService


class TargetCredentialVault:
    """Stores encrypted credentials and exposes plaintext only to audited admin callers."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        settings: Settings | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.audit = audit_service or AuditService(db)
        self.settings = settings or get_settings()

    @staticmethod
    def _require_admin(actor: User) -> None:
        if actor.role != UserRole.ADMIN:
            raise AuthorizationError("Only administrators can manage target credentials.")

    def _key(self, actor: User, target_id: UUID, action: str) -> bytes:
        configured_key = self.settings.TARGET_CREDENTIALS_ENCRYPTION_KEY
        if configured_key is None:
            self._record_failure(actor, target_id, action, "encryption_key_unavailable")
            raise ServiceUnavailableError("Target credential vault is not configured.")
        try:
            key = base64.b64decode(
                configured_key.get_secret_value(),
                altchars=b"-_",
                validate=True,
            )
        except (ValueError, TypeError):
            self._record_failure(actor, target_id, action, "encryption_key_invalid")
            raise ServiceUnavailableError("Target credential vault is not configured.") from None
        if len(key) != 32:
            self._record_failure(actor, target_id, action, "encryption_key_invalid")
            raise ServiceUnavailableError("Target credential vault is not configured.")
        return key

    @staticmethod
    def _associated_data(target_id: UUID) -> bytes:
        return f"target-credential:v1:{target_id}".encode("ascii")

    def _record_failure(self, actor: User, target_id: UUID, action: str, reason: str) -> None:
        self.audit.record_event(
            event_type="target.credentials.failure",
            resource_type="target",
            resource_id=str(target_id),
            action=action,
            outcome=AuditOutcome.FAILURE,
            actor=actor,
            metadata={"reason": reason},
            strict=True,
        )

    def get_status(self, target_id: UUID, actor: User) -> TargetCredentialStatusRead:
        self._require_admin(actor)
        self._require_target(target_id)
        record = self.db.get(TargetCredential, target_id)
        self.audit.record_event(
            event_type="target.credentials.viewed",
            resource_type="target",
            resource_id=str(target_id),
            action="status",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"configured": record is not None},
            strict=True,
        )
        if record is None:
            return TargetCredentialStatusRead(configured=False)
        return TargetCredentialStatusRead(
            configured=True,
            auth_type=record.auth_type,  # type: ignore[arg-type]
            updated_at=record.updated_at,
        )

    def set_credentials(
        self,
        target_id: UUID,
        payload: TargetCredentialWrite,
        actor: User,
    ) -> TargetCredentialStatusRead:
        self._require_admin(actor)
        target = self._require_target(target_id)
        if target.status == TargetStatus.ARCHIVED:
            raise NotFoundError("Target not found.")

        key = self._key(actor, target_id, "write")
        credential_data = {
            "username": payload.username,
            "secret": payload.secret.get_secret_value(),
            "header_name": payload.header_name,
        }
        plaintext = json.dumps(credential_data, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(key).encrypt(nonce, plaintext, self._associated_data(target_id))

        record = self.db.get(TargetCredential, target_id)
        if record is None:
            record = TargetCredential(
                workspace_id=self.workspace_id,
                target_id=target_id,
                auth_type=payload.auth_type,
                ciphertext=ciphertext,
                nonce=nonce,
                key_version=1,
                created_by=actor.id,
                updated_by=actor.id,
            )
            self.db.add(record)
            event_type = "target.credentials.created"
        else:
            record.auth_type = payload.auth_type
            record.ciphertext = ciphertext
            record.nonce = nonce
            record.key_version = 1
            record.updated_by = actor.id
            record.updated_at = datetime.now(UTC)
            event_type = "target.credentials.updated"
        self.db.flush()
        self.audit.record_event(
            event_type=event_type,
            resource_type="target",
            resource_id=str(target_id),
            action="write",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"auth_type": payload.auth_type},
            strict=True,
        )
        return TargetCredentialStatusRead(
            configured=True,
            auth_type=record.auth_type,  # type: ignore[arg-type]
            updated_at=record.updated_at,
        )

    def get_auth_material(self, target_id: UUID, actor: User) -> DecryptedTargetCredential:
        """Return plaintext only for in-process authorized use, with a mandatory audit entry."""
        self._require_admin(actor)
        self._require_target(target_id)
        record = self.db.get(TargetCredential, target_id)
        if record is None:
            raise NotFoundError("Target credentials not found.")
        key = self._key(actor, target_id, "use")
        try:
            plaintext = AESGCM(key).decrypt(
                record.nonce,
                record.ciphertext,
                self._associated_data(target_id),
            )
            secret_fields = json.loads(plaintext)
            credentials = DecryptedTargetCredential(
                target_id=target_id,
                auth_type=record.auth_type,
                username=secret_fields.get("username"),
                secret=secret_fields["secret"],
                header_name=secret_fields.get("header_name"),
            )
        except (
            InvalidTag,
            KeyError,
            TypeError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValidationError,
        ):
            self._record_failure(actor, target_id, "use", "decryption_failed")
            raise ServiceUnavailableError("Target credentials cannot be decrypted.") from None

        self.audit.record_event(
            event_type="target.credentials.used",
            resource_type="target",
            resource_id=str(target_id),
            action="use",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"auth_type": record.auth_type},
            strict=True,
        )
        return credentials

    def delete_credentials(self, target_id: UUID, actor: User) -> None:
        self._require_admin(actor)
        self._require_target(target_id)
        record = self.db.get(TargetCredential, target_id)
        if record is None:
            raise NotFoundError("Target credentials not found.")
        self.db.delete(record)
        self.db.flush()
        self.audit.record_event(
            event_type="target.credentials.deleted",
            resource_type="target",
            resource_id=str(target_id),
            action="delete",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            strict=True,
        )

    def _require_target(self, target_id: UUID) -> Target:
        if self.workspace_id is None:
            raise NotFoundError("Target not found.")
        filters = [
            Target.id == target_id,
            Target.workspace_id == self.workspace_id,
        ]
        if hasattr(self.db, "scalar"):
            target = self.db.scalar(select(Target).where(*filters))
        else:
            target = self.db.get(Target, target_id)
        if target is None:
            raise NotFoundError("Target not found.")
        return target
