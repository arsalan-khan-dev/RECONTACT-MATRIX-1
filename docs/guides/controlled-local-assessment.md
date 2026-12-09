# Controlled-local assessment

ReconTact Matrix keeps synthetic and controlled-local results separate:

- **Synthetic** runs the existing data-only profile and makes no network requests.
- **Controlled Local Fixture** uses a fixed adapter with a maximum of two sequential `GET`
  requests to `http://controlled-fixture:8081`. The fixture service is on the internal Compose
  network and exposes no host port. No request is made to the target record's URL.
- **Authorized Assessment Architecture** records governance metadata only. It has no executable
  adapter; dispatch is rejected rather than substituted with synthetic output.

## Requirements for a controlled-local run

1. The assessment must be approved and in progress.
2. An authorization record must be approved, currently valid, and include a safe evidence
   identifier. Evidence files, URLs, and uploads are not accepted.
3. The active approved scope policy must include the exact host identifier
   `controlled-fixture:8081`, both `/web` and `/api` path prefixes, and must not exclude either
   fixture endpoint.
4. The run plan must receive independent maker-checker approval.
5. Start the Celery worker using the Compose `worker` profile. The worker starts only after the
   fixture's internal health check passes.

The adapter disables redirects and environment proxies, only constructs fixed GET requests,
validates scope immediately before each request, limits each response to 64 KiB, and uses a
two-second request timeout. The worker is attached only to the internal Docker network.

## Result interpretation

Findings are low-confidence configuration observations from the built-in fixture, not confirmed
vulnerabilities. Evidence is provenance-tagged, and imported execution evidence is immutable.
HTTP security headers, cookie attributes, safe-method metadata, and the fixture's OpenAPI document
are inspectable. HTTPS enforcement, TLS certificate validity, and HSTS are explicitly reported as
unverified or not applicable because this fixture has no TLS endpoint. Reports and immutable
assessment snapshots include execution modes, adapter identifiers, run status, request counts,
and provenance.

This is not a public-target scanner. The adapter does not perform crawling, DNS reconnaissance, port
scanning, authentication, form submission, state-changing requests, exploitation, or arbitrary
endpoint discovery. Never treat this fixture workflow as proof that an external assessment is
authorized or safe.
