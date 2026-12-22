"""Request and response contracts for the encrypted target credential vault."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator


class TargetCredentialWrite(BaseModel):
    """Write-only authentication input; secret material is never serialized back."""

    model_config = ConfigDict(extra="forbid")

    auth_type: Literal["basic", "bearer", "api_key"]
    username: str | None = Field(default=None, min_length=1, max_length=1024)
    secret: SecretStr = Field(min_length=1, max_length=8192, repr=False)
    header_name: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("header_name")
    @classmethod
    def validate_header_name(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", value):
            raise ValueError("Header name must be a valid HTTP token.")
        return value

    @field_validator("secret")
    @classmethod
    def validate_secret_characters(cls, value: SecretStr) -> SecretStr:
        if any(ord(char) < 32 or ord(char) == 127 for char in value.get_secret_value()):
            raise ValueError("Credential secret must not contain control characters.")
        return value

    @model_validator(mode="after")
    def validate_auth_fields(self) -> "TargetCredentialWrite":
        if self.auth_type == "basic":
            if not self.username or self.header_name is not None:
                raise ValueError("Basic authentication requires a username and no header name.")
        elif self.auth_type == "bearer":
            if self.username is not None or self.header_name is not None:
                raise ValueError("Bearer authentication accepts only a secret.")
        elif self.auth_type == "api_key":
            if self.username is not None or self.header_name is None:
                raise ValueError("API key authentication requires a header name and secret.")
        return self


class TargetCredentialStatusRead(BaseModel):
    """Non-sensitive vault status; credential contents are intentionally omitted."""

    configured: bool
    auth_type: Literal["basic", "bearer", "api_key"] | None = None
    updated_at: datetime | None = None


class DecryptedTargetCredential(BaseModel):
    """Internal typed plaintext material; never used as an API response model."""

    model_config = ConfigDict(repr=False)

    target_id: UUID
    auth_type: Literal["basic", "bearer", "api_key"]
    username: str | None = None
    secret: SecretStr
    header_name: str | None = None
