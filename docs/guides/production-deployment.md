# ReconTact Matrix - Production Deployment Foundation

This configuration separates development from production and is not itself evidence of a
production-ready deployment.

## Configuration

Copy `.env.production.example` to `.env.production`, replace every `CHANGE_ME` value, and keep
the file outside source control. Generate `REDIS_PASSWORD` separately using
`python -c "import secrets; print(secrets.token_urlsafe(48))"` and keep it URL-safe (letters,
digits, `_`, and `-`; the generator produces these characters). Compose configures Redis
`requirepass` and injects the matching authenticated `REDIS_URL`, `CELERY_BROKER_URL`, and
`CELERY_RESULT_BACKEND` into both backend and worker. If connecting outside Compose, put the same
password in all three URLs.

Production startup rejects `ALLOW_DEV_REGISTRATION=true`.

## Initial administrator

Use the explicit command-line bootstrap once the database is reachable:

```powershell
Set-Location backend
python -m app.bootstrap_admin
```

The command prompts for credentials interactively and never prints the password. It succeeds only
when no active administrator exists and the bootstrap state has not completed.

## Compose

The production foundation file is `deploy/docker-compose.prod.yml`. It:

- exposes PostgreSQL and Redis only on the internal network
- keeps Redis protected mode enabled and authenticates Redis health checks without logging the password
- exposes the frontend only on loopback host port 8080
- stores PostgreSQL in a persistent volume
- stores report artifacts in a persistent named volume
- runs the backend, frontend, and internal controlled-local fixture with restart policies and
  resource limits
- starts no worker unless `docker compose --profile worker` is used with `WORKER_ENABLED=true`

TLS termination and public ingress must be added with a separately reviewed reverse proxy.

## Database operations

Run migrations through the existing Alembic entrypoint after starting PostgreSQL. Before any
deployment:

1. Back up PostgreSQL.
2. Run `alembic upgrade head`.
3. Verify `alembic current` and `alembic check`.
4. Recheck health and authentication.

Restore and backup procedures must use disposable or approved production backup infrastructure;
never test destructive restore procedures against a live database.

## Health

`/api/v1/health/live` is process liveness and should not depend on PostgreSQL or Redis.
`/api/v1/health/ready` is readiness and requires PostgreSQL and report storage. Redis is required
when `QUEUE_REQUIRE_REDIS=true`; otherwise its outage is reported but does not prevent record-only
application readiness. `/api/v1/health` remains a backward-compatible readiness summary.

The production Compose backend healthcheck uses `/api/v1/health/ready`.

## Worker activation

The worker is allowlisted to `worker.health`, `synthetic.run`, `controlled_local.run`, and
`authorized_config.run`.
The controlled-local task can only issue bounded read-only requests to the built-in fixture
service on the internal Docker network; it cannot use target-record URLs. The synthetic task
remains data-only. The authorized HTTPS configuration task is limited to one approved homepage
request and exact public hostname validation. Do not attach this worker to a general egress network;
any outbound route requires a separate allowlisting/proxy and egress-control review. Arbitrary
destinations, crawling, browser automation, subprocesses, and credential handling remain disabled.
The production network is internal-only, so the authorized HTTPS task cannot reach external
targets in this default deployment. Do not treat adapter registration as proof of external
execution readiness.

Start the application without a worker:

```powershell
docker compose --project-name recontact-matrix-prod --env-file .env.production -f deploy/docker-compose.prod.yml up --build -d
```

Start the worker only after explicit configuration:

```powershell
docker compose --profile worker --project-name recontact-matrix-prod --env-file .env.production -f deploy/docker-compose.prod.yml up --build -d
```

Set `WORKER_ENABLED=true` and `QUEUE_REQUIRE_REDIS=true` in `.env.production`. Starting the profile
without both settings is fail-closed.

## Backup and restore

PostgreSQL and report artifacts are durable only if their named volumes are backed up. Never run a
restore against the live database.

Create a logical PostgreSQL backup before migration or upgrade:

```powershell
docker exec recontact-matrix-prod-postgres-1 pg_dump -U recontact_prod -d recontact_matrix_prod -Fc -f /var/lib/postgresql/data/recontact.dump
docker cp recontact-matrix-prod-postgres-1:/var/lib/postgresql/data/recontact.dump ./recontact.dump
```

The container is not a backup destination. Copy backups to approved encrypted storage and rotate
them according to the deployment retention policy.

Restore only to an isolated disposable database:

```powershell
docker cp ./recontact.dump recontact-matrix-prod-postgres-1:/var/lib/postgresql/data/recontact.dump
docker exec recontact-matrix-prod-postgres-1 pg_restore -U recontact_prod -d recontact_matrix_restore --clean --if-exists /var/lib/postgresql/data/recontact.dump
```

Verify migrations and application health on the disposable database before any production cutover.
Back up `report_artifacts` alongside PostgreSQL so report database records and files remain
correlated:

```powershell
docker run --rm -v recontact-matrix-prod_report_artifacts:/data -v "${PWD}:/backup" alpine tar czf /backup/report-artifacts.tar.gz -C /data .
```

## Remaining production work

This foundation does not implement tenant isolation, worker execution, scanner integrations, WORM
audit storage, external secrets management, certificate management, HA, metrics, tracing, or
encrypted credential storage.
Optional Google Gemini assistance is available when backend-only keys are configured; production
deployments must inject them through a protected secrets mechanism. See the
[Gemini integration guide](gemini-integration.md) for shared-quota limitations and key handling.
