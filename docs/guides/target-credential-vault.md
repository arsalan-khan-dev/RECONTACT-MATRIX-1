# Target credential vault

The backend stores target authentication material in `target_credentials` using
AES-256-GCM. The encryption key is supplied as
`TARGET_CREDENTIALS_ENCRYPTION_KEY`, a URL-safe base64 encoding of exactly 32 random
bytes. It is not stored in PostgreSQL. Generate it with:

```powershell
python -c "import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

In production, inject the key from a secrets manager or equivalent protected runtime
configuration. Keep it separate from database credentials and database backups, restrict
access to the API processes that need it, and do not put it in source control, logs, or
support bundles. Production startup rejects a missing key; malformed keys are rejected by
configuration validation. Without a usable key, credential operations fail closed with
HTTP 503 and a secret-free audit event.

The key is essential to decrypt existing rows. Back it up through the secrets-management
system and test recovery. Losing it makes stored credentials unrecoverable. Changing the
key without migrating/re-encrypting the rows will make them unreadable; key rotation is
not yet automated. A deployment that changes keys must keep the previous key available
until an explicit re-encryption migration/rotation procedure is implemented.

After upgrading, apply Alembic migrations as for other database changes. Credential
records are one-per-target and are deleted when their target is deleted. Only Admins can
read credential status, write/replace credentials, or request in-process decryption.
Analyst and Viewer requests are denied and audited. There is deliberately no plaintext
read/export endpoint. Every write, deletion, decryption use, configuration failure, and
role denial is audited without secret values.
The migration creates an empty vault table; the existing target registry contains no
credential fields or plaintext records to transform.

The API accepts these write-only formats:

```http
PUT /api/v1/targets/{target_id}/credentials
Authorization: Bearer <admin access token>
Content-Type: application/json
```

```json
{"auth_type": "basic", "username": "lab-user", "secret": "password"}
```

```json
{"auth_type": "bearer", "secret": "token"}
```

```json
{"auth_type": "api_key", "header_name": "X-API-Key", "secret": "key"}
```

The response contains only `configured`, `auth_type`, and `updated_at`. `GET` on the same
resource returns the same non-sensitive status; `DELETE` removes the encrypted record.
Credential request bodies must only be sent over TLS in production. Do not include
credentials in target metadata, assessment reports, support tickets, or logs.

This vault does not itself make network requests or authorize assessment execution.
Existing assessment authorization, independent approval, scope, and egress controls remain
separate requirements. Decrypted material is available only through the backend's
admin-checked, audit-required in-process vault service, not an API response.
