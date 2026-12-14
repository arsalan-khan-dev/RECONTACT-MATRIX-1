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
2. A distinct built-in local-fixture consent record must be approved by an administrator other
   than its creator, currently valid, and include an evidence reference. Its hostname is fixed to
   `controlled-fixture`; it is not an authorization for an external system. Evidence files, URLs,
   and uploads are not accepted.
3. The active approved scope policy must include the exact host identifier
   `controlled-fixture:8081`, both `/web` and `/api` path prefixes, and must not exclude either
   fixture endpoint.
4. The run plan must receive independent maker-checker approval.
5. Start the Celery worker using the Compose `worker` profile. The worker starts only after the
   fixture's internal health check passes.

The dispatched adapter disables redirects and environment proxies, constructs only the two fixed
GET requests, validates scope immediately before each request, limits each response to 64 KiB, and
uses a one-second request timeout. The complete run has a 30-second execution deadline. The worker
is attached only to the internal Docker network.

## Result interpretation

Findings are low-confidence configuration observations from the built-in fixture, not confirmed
vulnerabilities. Evidence is provenance-tagged, and imported execution evidence is immutable.
HTTP security headers, cookie attributes, safe-method metadata, and the fixture's OpenAPI document
are inspectable. HTTPS enforcement, TLS certificate validity, and HSTS are explicitly reported as
unverified or not applicable because this fixture has no TLS endpoint. Reports and immutable
assessment snapshots include execution modes, adapter identifiers, run status, request counts,
and provenance.

This is not a public-target scanner. The dispatched adapter does not perform browser crawling, DNS
reconnaissance, port scanning, authentication, form submission, state-changing requests,
exploitation, or arbitrary endpoint discovery. Never treat this fixture workflow as proof that an
external assessment is authorized or safe.

## Recovering an expired worker run

An administrator can recover a controlled-local run that remains `running` only after its deadline
and an additional 60-second grace period. The API checks that the worker reports no matching task
as active, reserved, or scheduled; if worker status cannot be verified, recovery is denied. Recovery
marks the run failed with an audit event and an explicit unknown request count; it does not invent
results, delete persisted data, or retry fixture requests.

## Optional ZAP and Nuclei scaffolding

The adapter catalog also lists disabled OWASP ZAP and Nuclei local-fixture entries. These are
scaffolds, not run-dispatch adapters: they are not registered for assessment execution and accept no
target URL. Their separate `local-scanners` Compose profile pins each container to the internal
`controlled-fixture` service. The scanners share a dedicated internal-only network with that fixture
and cannot reach the application, database, Redis, or public networks. ZAP is configured for a
baseline/passive run without spidering; Nuclei receives one checked-in GET-only template, with
redirects and Interactsh disabled. Both have bounded time/resource settings and write reports to the
`scanner_reports` volume.

The Python scaffold applies per-scanner deadlines, checks governed fixture scope before invoking a
runner, rejects reports mentioning URLs outside the fixture/path allowlist, and caps report size and
finding count. Raw response evidence is omitted during normalization. A runner that launches these
containers and imports their report volume is deliberately not connected to the worker or run
dispatch. Do not enable either catalog entry until that controlled runner boundary is implemented and
reviewed.

The optional images are pinned (`ghcr.io/zaproxy/zaproxy:2.16.1` and
`projectdiscovery/nuclei:v3.4.10`) but are not part of the default Compose startup. Only invoke the
named services with their checked-in commands; do not override the target, command, network, or
template. Scanner images must be obtained explicitly before use. The application does not pull
images automatically or accept external scanner targets.
