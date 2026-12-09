# Authorized HTTPS configuration assessment

The `authorized_config` mode is a narrowly bounded passive configuration check. It is not a
general-purpose scanner. The adapter sends one `GET /` request over HTTPS to the exact hostname
pinned in the run plan and approved in both the current authorization record and scope-policy
version.

## Required approvals

1. An Analyst creates the authorization record with its exact hostname(s), authorized party,
   assessment purpose, evidence identifier and metadata, and validity window.
2. A distinct Admin reviews the record and explicitly verifies ownership. Missing, ambiguous,
   rejected, revoked, or expired authorization cannot be used.
3. The exact hostname must also appear in the approved scope policy. The target record must point
   to an HTTPS homepage on port 443 with no user information, path, query, or fragment.
4. A separate Admin approves the immutable run plan. The worker revalidates the target, scope
   version, authorization, hostname, and approval immediately before the request.

Wildcards and IP-literal hostnames are not accepted. A changed target hostname or scope version
invalidates the run.

## Network and data boundaries

- One fixed HTTPS homepage `GET`; no redirects are followed.
- DNS results are checked before connecting. Every returned address must be globally routable;
  the connection is pinned to one validated address and uses the approved hostname for TLS
  certificate verification.
- The adapter has an 8-second total timeout, 2-second connect/read timeouts, a 16 KiB response
  header cap, and a 64 KiB total response cap.
- Only one authorized run per exact hostname can be in flight in the worker database at a time.
  The pinned scope policy's `max_requests_per_sec` is enforced between homepage requests.
- The adapter records status, certificate validity dates, selected security-header indicators, and
  cookie security attributes. It does not retain response bodies, raw header values, cookie names,
  or cookie values.
- No crawling, recursive endpoint discovery, port scanning, credentials, authentication, form
  submission, state changes, payloads, scripts, subprocesses, or arbitrary tasks are supported.
- Findings distinguish observed configuration from tentative concerns. Missing headers or cookie
  flags are informational observations, not proof of exploitability. The result also lists
  properties that were not tested.

## Deployment limitation

The default Docker Compose worker is attached to the internal-only `recontact_internal` network.
It cannot reach external targets, by design. Do not attach it to a general-purpose egress network
to make this mode work. A deployment that intends to make approved external requests must first
provide a reviewed egress-control mechanism that enforces the same destination constraints.

The adapter tests use mocked DNS and transport only. No external target request has been performed
as part of this implementation. Automated verification does not establish authorization for any
domain.

## Local worker startup

Start the normal development services:

```powershell
docker compose --env-file .env -f deploy/docker-compose.yml up --build -d
```

Opt in to the fixed worker after setting `WORKER_ENABLED=true` and `QUEUE_REQUIRE_REDIS=true` in
`.env`:

```powershell
docker compose --env-file .env -f deploy/docker-compose.yml --profile worker up --build -d worker
```

In this default configuration, the worker can run synthetic and controlled-local jobs; outbound
authorized HTTPS requests remain blocked by the internal-only network.
