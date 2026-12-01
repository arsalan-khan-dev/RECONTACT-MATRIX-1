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

3. Set both `POSTGRES_PASSWORD` and the matching password inside `DATABASE_URL` in `.env`:
   - `JWT_SECRET_KEY`: Random 32+ char string (must not contain `CHANGE_ME`).
   - `POSTGRES_PASSWORD`: Strong local dev database password.
   - `DATABASE_URL`: `postgresql+psycopg://<user>:<password>@postgres:5432/<db>`
   - `ALLOW_DEV_REGISTRATION`: `true` for local dev account creation via `/api/v1/auth/register` (set `false` outside dev).

> **Security Rule:** `.env` is ignored by `.gitignore`. Never commit `.env` or real credentials.

## Running with Docker Compose

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up --build
```

On startup, `backend` automatically executes `alembic upgrade head` via `backend/docker-entrypoint.sh` before starting Uvicorn on port `8000`.

### Services & Network Isolation

| Service | Network(s) | Host Port | Purpose |
| :--- | :--- | :--- | :--- |
| `postgres` | `recontact_internal` | None | PostgreSQL 16 database |
| `redis` | `recontact_internal` | None | Redis 7 broker/cache |
| `backend` | `recontact_internal`, `recontact_edge` | `127.0.0.1:8000` | FastAPI API + Alembic |
| `frontend` | `recontact_edge` | `127.0.0.1:5173` | Vite React UI |

## Running Tests

### Backend Tests (Inside Running Compose Backend)
```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec \
  -e TEST_DATABASE_URL="$DATABASE_URL" backend pytest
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
- **PostgreSQL auth error after changing `.env`:** Run `docker compose --env-file .env -f deploy/docker-compose.yml down -v` to re-initialize the Postgres volume with the updated credentials.
