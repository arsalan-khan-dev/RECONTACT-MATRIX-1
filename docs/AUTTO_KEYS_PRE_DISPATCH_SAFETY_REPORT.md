# Autto keys — Pre-Dispatch Safety Gate Report

**Date:** 2026-12-15  
**Target:** `Autto keys` (`1f039895-bbc1-4cea-9e7c-5bdc69874205`)  
**Assessment:** `Auto` (`d1b9dd47-268d-46e5-8257-96816c09bf58`, `status = approved`)  
**Scope Policy:** `799f7500-32a7-4753-816c-31a976eec1ad` (`v1`, `approved` / `active`, `max_requests_per_sec = 2`, `conservative`, `allowed_hostnames = ["auttokeys.com"]`, `allowed_path_prefixes = ["/"]`, `excluded_paths = ["/admin/", "/login/", "/account/", "/checkout/", "/payment/"]`)  
**Authorization:** `auth1` (`12a9a94d-bd84-426b-924c-41876c95dc45`, `approved`, `ownership_verification_status = verified`)  
**Worker State:** `WORKER_ENABLED = False` (worker stopped; zero live requests sent to `auttokeys.com`)

---

## 1. Implementation Status

1. **Connection-Time DNS-Rebinding Protection & IP Pinning (`backend/app/services/universal_http_engine.py`):**
   - Added `_PinnedTcpBackend(httpcore.SyncBackend)` which verifies `host == allowed_hostname` and `port == allowed_port` at TCP connect time, connects directly to the pre-validated `pinned_ips[0]` literal IP, re-validates the IP against private/loopback/link-local/metadata rules, and verifies `sock.getpeername()[0] == target_ip` (raising `dns_rebinding_detected` on mismatch).
   - Added a second `_resolve_and_validate_destination(hostname, port)` check immediately before connecting; if DNS resolution changes between pre-flight validation and connection, the request is aborted as `dns_rebinding_detected`.
   - `follow_redirects=False` and `max_redirects=0` remain enforced; any `3xx` response is recorded as `redirect_rejected` (`outcome="skipped"`).

2. **Dedicated Restricted Worker Egress Design (`deploy/docker-compose.secondpc.egress.yml`, `deploy/scripts/worker-egress-firewall.sh`):**
   - Created opt-in Compose override `deploy/docker-compose.secondpc.egress.yml` (validated with `docker compose ... config --quiet` → exit `0`), adding `recontact_egress_restricted` (`172.31.13.0/24`) and `NET_ADMIN` only when explicitly invoked.
   - `deploy/scripts/worker-egress-firewall.sh` sets `iptables -P OUTPUT DROP`, permits only `lo`, Docker DNS (`127.0.0.11:53`), `recontact_internal` (`172.31.10.0/24` → `5432`/`6379`), and outbound TCP `443` to explicitly resolved `ALLOWED_EGRESS_IPS` for `auttokeys.com`, while explicitly dropping `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16` (cloud metadata), and `224.0.0.0/4`.
   - Default `deploy/docker-compose.secondpc.full.yml` and `.env` (`WORKER_ENABLED=false`) remain untouched.

3. **Read-Only Modules & Task Allowlist:**
   - All 8 `UNIVERSAL_MODULES` (`http_security_headers`, `tls_configuration`, `cors_configuration`, `openapi_discovery`, `api_auth_metadata`, `api_response_configuration`, `rate_limit_observation`, `safe_endpoint_discovery`) use only `DEFAULT_ALLOWED_METHODS = {"GET", "HEAD", "OPTIONS"}`.
   - `ALLOWED_TASK_NAMES` allows only `authorized_config.run`, `authorized_live.run`, `controlled_local.run`, `synthetic.run`, `worker.dispatch_outbox`, and `worker.health` on `recontact.queue`.

---

## 2. Verification & Test Results

- **Ruff Lint (`docker exec rtm-secondpc-backend-1 python -m ruff check app/services/universal_http_engine.py tests/test_universal_live_engine.py`):** `All checks passed!` (exit `0`).
- **Universal Engine & Safety-Gate Suite (`docker exec rtm-secondpc-backend-1 python -m pytest tests/test_universal_live_engine.py -q`):** **12 passed, 1 warning in 5.02s** (exit `0`), covering:
  - Approved hostname (`auttokeys.com`) & HTTPS destination (`MockTransport`, zero live requests).
  - Rejected HTTP redirects (`301`/`302` → `redirect_rejected`).
  - Rejected private (`10.0.0.1`, `172.16.0.5`, `192.168.1.10`), loopback (`127.0.0.1`), and link-local/metadata (`169.254.169.254`) IPs.
  - DNS resolution change between validation and connection (`dns_rebinding_detected`) and `_PinnedTcpBackend` host/port mismatch rejection.
  - `Autto keys` excluded paths (`/admin/`, `/login/`, `/account/`, `/checkout/`, `/payment/`) and read-only methods (`GET`/`HEAD`/`OPTIONS`).
  - `RunDispatchService.dispatch()` rejection when `WORKER_ENABLED=False` (`ServiceUnavailableError`) or run is not `approved` (`ConflictError`).
- **Compose Egress Config (`docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml config --quiet`):** Exit `0`.

---

## 3. Remaining Blockers Before Live Execution

1. **Target `base_url` Scheme (`http://auttokeys.com`):** The `Autto keys` target record currently stores `http://auttokeys.com`. External `authorized_live` targets require `https://` (`insecure_scheme_rejected` for `http://`). Update `Autto keys` `base_url` to `https://auttokeys.com` in the Targets UI before creating/dispatching the run.
2. **Explicit Authorization Required:** `WORKER_ENABLED` is `false` and `rtm-secondpc-worker-1` is stopped. Worker startup with restricted egress requires explicit operator authorization.

---

## 4. Exact Operator Steps (When Authorized)

1. **Update Target Scheme:** In `http://127.0.0.1:5175/targets/1f039895-bbc1-4cea-9e7c-5bdc69874205`, edit `base_url` to `https://auttokeys.com`.
2. **Create, Submit & Approve Run:**
   - As `arsalan@gmail.com` on assessment `Auto` (`d1b9dd47-268d-46e5-8257-96816c09bf58`), select **Authorized Live Web & API Assessment**, keep the 8 modules, click **Create authorized live assessment run**, then **Submit** the run.
   - As `khanghere@gmail.com`, **Approve** the run on `/runs/{run_id}`.
3. **Resolve Approved IP & Start Restricted-Egress Worker:**
   ```powershell
   $ips = ([System.Net.Dns]::GetHostAddresses("auttokeys.com") | Where-Object { $_.AddressFamily -eq "InterNetwork" } | ForEach-Object { $_.IPAddressToString }) -join ","
   $env:ALLOWED_EGRESS_IPS = $ips
   python -c "from pathlib import Path; p=Path('.env'); p.write_text(p.read_text(encoding='utf-8').replace('WORKER_ENABLED=false','WORKER_ENABLED=true',1), encoding='utf-8')"
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml up -d --no-deps --force-recreate backend
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml --profile worker up -d worker
   docker cp deploy/scripts/worker-egress-firewall.sh rtm-secondpc-worker-1:/tmp/worker-egress-firewall.sh
   docker exec -u 0 rtm-secondpc-worker-1 sh /tmp/worker-egress-firewall.sh
   ```
4. **Dispatch & Publish Outbox Once:**
   - Click **Dispatch** on `/runs/{run_id}` as `khanghere@gmail.com`, then run:
   ```powershell
   docker exec rtm-secondpc-backend-1 python -m app.workers.outbox_dispatcher --limit 10
   ```
5. **Cleanup After Run Completes:**
   ```powershell
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml --profile worker stop worker
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml --profile worker rm -f worker
   python -c "from pathlib import Path; p=Path('.env'); p.write_text(p.read_text(encoding='utf-8').replace('WORKER_ENABLED=true','WORKER_ENABLED=false',1), encoding='utf-8')"
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml up -d --no-deps --force-recreate backend
   ```
