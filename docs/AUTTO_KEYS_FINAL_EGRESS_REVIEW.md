# Autto keys — Final Independent Egress Gate Review

**Date:** 2026-12-15  
**Reviewed Artifacts:**
- `docs/AUTTO_KEYS_PRE_DISPATCH_SAFETY_REPORT.md` (Section 4)
- `deploy/docker-compose.secondpc.egress.yml`
- `deploy/scripts/worker-egress-firewall.sh`
- `backend/app/services/universal_http_engine.py`
- `backend/app/services/target_service.py`

**Static & Isolated Checks Run:**
- `docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml config --quiet` → `compose_exit=0`
- `docker exec rtm-secondpc-backend-1 sh -c "which iptables ip6tables 2>&1 || true"` → empty (neither binary is installed in the `python:3.12-slim` image)
- `docker exec rtm-secondpc-backend-1 python -m ruff check app/services/universal_http_engine.py tests/test_universal_live_engine.py` → `All checks passed!`
- `docker exec rtm-secondpc-backend-1 python -m pytest tests/test_universal_live_engine.py -q` → `12 passed, 1 warning in 5.83s`
- `WORKER_ENABLED=False` confirmed unchanged; no worker started, no live requests or DB changes made.

---

## Criterion-by-Criterion Verdict

| # | Requirement | Verdict | Findings & Evidence |
|---|---|---|---|
| 1 | Firewall rules isolated to worker container (cannot affect Postgres, Redis, backend, frontend) | **PASS** | `worker` runs in its own container network namespace (`recontact_internal` + `recontact_egress_restricted`, no `network_mode: host`). `iptables` rules inside `worker` affect only `worker`. |
| 2 | Firewall initialization fails closed; worker must not start if firewall installation or validation fails | **FAIL** | (a) `AUTTO_KEYS_PRE_DISPATCH_SAFETY_REPORT.md` Section 4 starts `worker` (`up -d worker`) *before* `docker cp` + `docker exec ... worker-egress-firewall.sh`, so `celery` runs unprotected until manual `exec`. (b) `iptables` and `ip6tables` are **not installed** in the `python:3.12-slim` backend/worker image (`which iptables ip6tables` returned empty). |
| 3 | Only explicitly approved `auttokeys.com` destination IPs can receive outbound TCP 443 | **FAIL** | Because `recontact_egress_restricted` is a standard NAT `bridge` network and `iptables` is missing / applied post-start, outbound TCP `443` restriction is not enforced fail-closed at the container network layer before `celery` starts. |
| 4 | DNS changes, alternate IPs, IPv6, redirects, and hostname/port mismatches cannot bypass destination restrictions | **PARTIAL** | **Application layer PASS:** `UniversalHttpEngine` + `_PinnedTcpBackend` enforces pre-connect DNS stability (`dns_rebinding_detected`), literal IP pinning, `getpeername()` check, `follow_redirects=False` (`redirect_rejected`), and host/port validation (`12/12` tests pass). **Firewall layer FAIL:** `worker-egress-firewall.sh` configures IPv4 `iptables` only and omits `ip6tables` (`OUTPUT DROP` for IPv6). |
| 5 | DNS and internal service access limited to minimum required | **PASS** | `worker-egress-firewall.sh` limits DNS to `127.0.0.11:53` (UDP/TCP) and internal traffic to `172.31.10.0/24` ports `5432` (Postgres) and `6379` (Redis). |
| 6 | Restarting or recreating the worker cannot silently remove the firewall | **FAIL** | `docker cp` into `/tmp/worker-egress-firewall.sh` + `docker exec` is ephemeral. Any container restart or recreate wipes `iptables` rules and `/tmp` while `celery` starts immediately without the firewall. |
| 7 | Operator commands in Section 4 do not enable unrestricted egress or affect another Compose project | **PASS** | Commands are strictly scoped to `-p rtm-secondpc` and `-f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml`, leaving `recontact-matrix` and `rtm-devrun` untouched. |
| 8 | Target URL update to HTTPS is configuration-only and does not trigger a request | **PASS** | Verified in `backend/app/services/target_service.py` (`TargetService.update_target`, lines 127–165): updates metadata in PostgreSQL and records an audit event with zero network I/O. |

---

## Remaining Blockers (Must Be Resolved Before Live External Dispatch)

1. **Install `iptables` (and `ip6tables`) or use a dedicated egress-enforcing sidecar/init container:** Currently `iptables` is not present in `backend/Dockerfile` (`python:3.12-slim`).
2. **Enforce fail-closed startup in `docker-compose.secondpc.egress.yml`:** Bind-mount `deploy/scripts/worker-egress-firewall.sh` read-only and run it **inside the worker entrypoint/command before `exec celery ...`** (or via a shared network-namespace init/sidecar container) so `celery` **never** starts if firewall setup fails, and survives container restarts/recreates.
3. **Add IPv6 `ip6tables` `OUTPUT DROP`** (or disable IPv6 on `recontact_egress_restricted`) in `worker-egress-firewall.sh`.
4. **Update `Autto keys` target `base_url`** from `http://auttokeys.com` to `https://auttokeys.com` in the UI.
