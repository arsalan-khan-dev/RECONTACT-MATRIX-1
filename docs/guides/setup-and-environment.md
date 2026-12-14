# Setup and Environment Configuration Guide

## Prerequisites

- **Docker Engine & Docker Compose v2+**
- **Git**
- Optional for local non-container test runs: **Python 3.12+** and **Node.js 22+ / npm**

## Environment Configuration

1. Copy `.env.example` to `.env` at the repository root:
   ```bash
   cp .env.example .env
   ```

2. Generate a secure JWT signing key (32+ characters):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

3. Generate the separate AES-256 target-credential vault key:
   ```bash
   python -c "import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```
   Set `TARGET_CREDENTIALS_ENCRYPTION_KEY` only through protected runtime configuration in
   production. Keep it separate from the database and its backups. Production startup fails if
   this key is missing or malformed. See the [Target credential vault guide](target-credential-vault.md)
   for access, audit, backup, and key-rotation limitations.

4. Generate a separate Redis password:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Set `REDIS_PASSWORD` in `.env`. Use URL-safe characters only (the command above does); this
   avoids ambiguity when the password is included in Redis connection URLs. The Compose file
   requires this variable, configures Redis `requirepass` while retaining protected mode, and
   injects the matching authenticated `REDIS_URL`, `CELERY_BROKER_URL`, and
   `CELERY_RESULT_BACKEND` into both backend and worker. If connecting outside Compose, use the
   same password in those three URLs.

5. Set both `POSTGRES_PASSWORD` and the matching password inside `DATABASE_URL` in `.env`:
   - `JWT_SECRET_KEY`: Random 32+ char string (must not contain `CHANGE_ME`).
   - `REDIS_PASSWORD`: Random URL-safe secret (must not contain the example placeholder).
   - `POSTGRES_PASSWORD`: Strong local dev database password.
   - `DATABASE_URL`: `postgresql+psycopg://<user>:<password>@postgres:5432/<db>`
   - `ALLOW_DEV_REGISTRATION`: `true` for local dev account creation via `/api/v1/auth/register` (set `false` outside dev).

> **Security Rule:** `.env` is ignored by `.gitignore`. Never commit `.env` or real credentials.

### Optional Gemini Assistance

Gemini features are optional and configured only in the backend environment. Set `GEMINI_API_KEY_1`
and optionally `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`, etc. in `.env` or the deployment secrets
manager. The backend discovers any numbered keys automatically. Set `GEMINI_MODEL` if you need a
different supported Gemini model. No key is required to run other application features; local
deterministic advisory records remain available. See the [Gemini integration guide](gemini-integration.md)
for key rotation, shared quota behavior, and error handling.

## Running with Docker Compose

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up --build
```
The worker is opt-in:
```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile worker up --build
```
Set `WORKER_ENABLED=true` before starting the worker profile.

On startup, `backend` automatically executes `alembic upgrade head` via `backend/docker-entrypoint.sh` before starting Uvicorn on port `8000`.

## Isolated Acceptance Runtime

The acceptance runtime is a separate Compose project and never uses the root `.env`. It connects to
the existing `rtm-devrun` PostgreSQL server only through the dedicated database
`rtm_acceptance_20261207_2147`; it uses its own Redis service, network, report volume and host
ports. Backend and worker startup verify `SELECT current_database()` against the expected
database before migrations or task processing. Test mode refuses the authoritative
`recontact_matrix` name and fails closed if the expected database identity cannot be verified.

The isolated runtime also joins the existing internal-only `rtm-devrun_recontact_internal`
network to reach PostgreSQL and the built-in `controlled-fixture` service. It has no host-published
Redis port and does not attach to the production-like frontend edge network.

Resource prerequisites: do not launch while the host is under sustained CPU pressure or has less
than 2 GiB available memory. The acceptance services have CPU and memory limits, but those limits
do not make startup safe when the host is already saturated.

1. Copy the placeholders file and edit the copy. Never put real values in the example:
   ```powershell
   Copy-Item .env.acceptance.example .env.acceptance
   ```
2. Set `ACCEPTANCE_DATABASE_URL` to the existing `recontact_app` credentials and the exact
   database name `rtm_acceptance_20261207_2147`, using a URL-encoded password if necessary.
   Generate distinct URL-safe Redis and JWT secrets for this test runtime.
3. Verify the configured database name without starting services:
   ```powershell
   docker compose --env-file .env.acceptance -f deploy/docker-compose.acceptance.yml --project-name rtm-acceptance config --quiet
   ```
   To inspect resolved database identity without printing credentials, query the database from
   the existing PostgreSQL container:
   ```powershell
   docker exec rtm-devrun-postgres-1 psql -U recontact_app -d rtm_acceptance_20261207_2147 -Atc "SELECT current_database(), version_num FROM alembic_version"
   ```
4. Only after resource headroom is adequate and runtime launch is explicitly authorized, start:
   ```powershell
   docker compose --env-file .env.acceptance -f deploy/docker-compose.acceptance.yml --project-name rtm-acceptance --profile acceptance up --build -d
   ```

The isolated frontend is at `http://127.0.0.1:5174` and its API is at
`http://127.0.0.1:18000`. Redis is internal-only. For the one-time Admin bootstrap, use the
application-supported command with an interactive prompt:
```powershell
docker compose --env-file .env.acceptance -f deploy/docker-compose.acceptance.yml --project-name rtm-acceptance exec -it acceptance-api python -m app.bootstrap_admin
```
Create the Analyst through the isolated UI's development registration flow. Do not register test
accounts through the authoritative frontend on port `5173`.

Stop the isolated services without deleting data:
```powershell
docker compose --env-file .env.acceptance -f deploy/docker-compose.acceptance.yml --project-name rtm-acceptance stop
```
If containers need to be removed, `down` without `-v` preserves the named report volume; it does
not remove or alter either PostgreSQL database. Never use `down -v`. For recovery, inspect
`ps`, `logs`, and the DB identity first; correct the isolated environment file and start the
project again. Do not point recovery commands at the authoritative Compose project.

### Services & Network Isolation

| Service | Network(s) | Host Port | Purpose |
| :--- | :--- | :--- | :--- |
| `postgres` | `recontact_internal` | None | PostgreSQL 16 database |
| `redis` | `recontact_internal` | None | Redis 7 broker/cache |
| `backend` | `recontact_internal`, `recontact_edge` | `127.0.0.1:8000` | FastAPI API + Alembic |
| `worker` | `recontact_internal` | None | Opt-in allowlisted Celery worker |
| `frontend` | `recontact_edge` | `127.0.0.1:5173` | Vite React UI |

## Running Tests

### Backend Tests (Inside Running Compose Backend)
```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec \
  -e TEST_DATABASE_URL="$DATABASE_URL" backend pytest
```

Gemini-specific tests use mocked responses and make no provider requests:
```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest tests\test_gemini_service.py tests\test_config.py
```

### Frontend Tests & Typecheck
```bash
cd frontend
npm install
npm run lint
npm test
npm run build
```

## Troubleshooting

- **Backend fails startup validation:** Check that `JWT_SECRET_KEY` is at least 32 characters and neither `JWT_SECRET_KEY` nor `DATABASE_URL` contains `CHANGE_ME`.
- **`/api/v1/auth/register` returns 403:** Set `ALLOW_DEV_REGISTRATION=true` in `.env` and restart `backend`.
- **PostgreSQL auth error after changing `.env`:** Changing `POSTGRES_PASSWORD` does not change the password stored in an existing database volume. Preserve the volume and use its valid credentials, or plan a password change only after verifying a backup. Never use `docker compose down -v` on a database volume with data to preserve; use a separate disposable Compose project for clean test databases.
