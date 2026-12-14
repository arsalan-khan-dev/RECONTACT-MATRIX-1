# ReconTact Matrix - User Run and Operation Manual

## Start the Local Application

From the repository root:

```powershell
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

Do not delete named volumes or the database to reset services.

## URLs

- Frontend: http://127.0.0.1:5173
- Backend API: http://127.0.0.1:8000/api/v1
- Live health: http://127.0.0.1:8000/api/v1/health/live
- Ready health: http://127.0.0.1:8000/api/v1/health/ready

## Login and Bootstrap

Create a valid `.env` from `.env.example`. Set a strong `JWT_SECRET_KEY`, PostgreSQL password, Redis password, and `TARGET_CREDENTIALS_ENCRYPTION_KEY`. The encryption key must be a URL-safe base64 encoding of 32 random bytes.

Development registration can be enabled only by setting `ALLOW_DEV_REGISTRATION=true` with `APP_ENV=development`. Otherwise bootstrap the initial administrator with:

```powershell
docker exec recontact-matrix-backend-1 python /app/app/cli/bootstrap_admin.py
```

Use the exact CLI prompts or environment/arguments documented in `backend/app/cli/bootstrap_admin.py`. Never place credentials in source code or logs.

## Controlled Local Demonstration

1. Log in to the frontend.
2. Open Targets and add or review the controlled local target.
3. Open Scope Policies and ensure the fixture authorization and scope are active.
4. Create an assessment and submit it.
5. An independent Admin or authorized approver approves or rejects the plan.
6. Dispatch the approved controlled-local run.
7. Open Findings, Evidence, and Reports to inspect the result and snapshot.

The built-in controlled fixture is the only browser fixture. ZAP and Nuclei profiles remain disabled and must not be pointed at arbitrary targets.

## Assessment Operations

- Pause and resume from the Assessment Run interface.
- Cancel only while the run is cancellable.
- Use reports for PDF/JSON export where available.
- Review audit logs for authenticated actions and run events.
- Credential values are write-only and are never displayed or exported.

## Troubleshooting

- If PostgreSQL is starting, wait for `healthy`; do not restart or delete its volume.
- If the backend restarts, inspect `docker logs recontact-matrix-backend-1`.
- If Redis is unreachable, verify `REDIS_PASSWORD` and URL consistency.
- If startup rejects settings, remove placeholder values and regenerate keys.
- If Playwright times out, verify the controlled-fixture service is healthy and Chromium is included in the rebuilt backend image.
- Gemini/OpenAI features are unavailable by design.
