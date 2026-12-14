# ReconTact Matrix - Environment Setup Report

## Verified Environment

- Windows 10/11 host
- Docker Engine 29.10.1
- Docker Compose 5.8.1
- Python 3.12
- PostgreSQL 16
- Redis 7
- Node.js 26.15.0
- npm 11.21.3

## Backend

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e "backend[dev]"
cd backend
./.venv/Scripts/python.exe -m ruff check app tests
./.venv/Scripts/python.exe -m pytest -q
```

The container backend suite was also run with the isolated acceptance database and passed 186 tests.

## Frontend

```powershell
cd frontend
npm.cmd ci
npm.cmd test
npm.cmd run lint
npm.cmd run build
```

Verified: 54 tests passed; lint and production build passed.

## Docker

```powershell
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

PostgreSQL, Redis, backend, worker, frontend, and controlled fixture are configured as an isolated local stack.

## Database

The live migration head is `0013_merge_heads`. Migrations are applied automatically by the backend entrypoint and must be verified with:

```powershell
docker exec recontact-matrix-postgres-1 psql -U recontact_app -d recontact_matrix -c "select version_num from alembic_version;"
docker exec recontact-matrix-backend-1 alembic heads
```

The isolated acceptance database is `rtm_acceptance_20261207_2147`; migration and suite runs must not use the authoritative database.

## Secrets

Copy `.env.example` to `.env`, replacing every placeholder. Keep `.env` ignored and uncommitted. Generate separate strong values for JWT, PostgreSQL, Redis, and target credential encryption. The vault key must encode exactly 32 random bytes.
