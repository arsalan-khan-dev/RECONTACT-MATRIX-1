# Autto keys — Egress Gate Blockers Fix Report

**Date:** 2026-12-15  
**Source of Truth:** `docs/AUTTO_KEYS_FINAL_EGRESS_REVIEW.md`  
**Safety State:** `WORKER_ENABLED = False`, worker stopped, zero live requests sent to `auttokeys.com`, no Git commit/push.

---

## 1. Exact Changes Implemented

1. **Reproducible Worker Image with `iptables` & `ip6tables` (`backend/Dockerfile`):**
   - Added `iptables` (which provides both `iptables` and `ip6tables`) to the `apt-get install` layer alongside `libatomic1`.
2. **Fail-Closed IPv4 + IPv6 Egress Script (`deploy/scripts/worker-egress-firewall.sh`):**
   - Added explicit binary checks (`command -v iptables`, `command -v ip6tables`) and `ALLOWED_EGRESS_IPS` validation; exits `1` (fail-closed) if any check fails.
   - Added IPv6 default-deny (`ip6tables -F OUTPUT`, `ip6tables -P OUTPUT DROP`, `lo` only, `DROP` all other IPv6) so IPv6 cannot bypass IPv4 rules.
   - Preserved IPv4 `iptables -P OUTPUT DROP`, Docker DNS (`127.0.0.11:53`), `recontact_internal` (`172.31.10.0/24` → `5432`/`6379`), explicit `DROP` for private/loopback/link-local/metadata (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16`, `224.0.0.0/4`), and `ACCEPT` TCP `443` only for `ALLOWED_EGRESS_IPS`.
   - Added post-apply verification (`iptables -S OUTPUT | grep -q "^-P OUTPUT DROP$"` and `ip6tables -S OUTPUT | grep -q "^-P OUTPUT DROP$"`).
3. **Persistent, Fail-Closed Startup in Compose (`deploy/docker-compose.secondpc.egress.yml`):**
   - Bind-mounted `./scripts/worker-egress-firewall.sh:/usr/local/bin/worker-egress-firewall.sh:ro` (no manual `docker cp`).
   - Configured `user: "0:0"` and `entrypoint` to execute `/usr/local/bin/worker-egress-firewall.sh && exec su -s /bin/sh appuser -c 'exec /usr/local/bin/docker-entrypoint.sh "$@"' --` so:
     - Firewall rules are applied and verified **before** Celery starts.
     - If firewall installation or verification fails, Celery never starts.
     - Privilege drops back to `appuser` before `docker-entrypoint.sh`.
     - Restarting or recreating `rtm-secondpc-worker-1` always re-applies the firewall.
4. **Target `base_url` Updated to HTTPS (Config-Only):**
   - Verified `TargetService.update_target` performs zero network requests (`target_service.py`), and updated `Autto keys` (`1f039895-bbc1-4cea-9e7c-5bdc69874205`) `base_url` to `https://auttokeys.com` with audit logging (`target.updated`).
5. **Automated Tests (`backend/tests/test_universal_live_engine.py`):**
   - Added `test_worker_egress_compose_and_firewall_fail_closed` verifying Dockerfile `iptables`, Compose read-only mount + `&&` startup ordering, IPv6 + IPv4 `OUTPUT DROP` + metadata block, and fail-closed exit.

---

## 2. Verification & Test Results

- **Compose Egress Config (`docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml config --quiet`):** Exit `0`.
- **Ruff Lint (`docker exec rtm-secondpc-backend-1 python -m ruff check tests/test_universal_live_engine.py`):** `All checks passed!`.
- **Universal Live Engine Suite (`docker exec rtm-secondpc-backend-1 python -m pytest tests/test_universal_live_engine.py -q`):** `12 passed, 1 skipped` (`5.78s`; `test_worker_egress_compose_and_firewall_fail_closed` skipped inside `rtm-secondpc-backend-1` because `deploy/` is not mounted into `/app`).
- **Fail-Closed Container Shell Check (`docker run --rm -e ALLOWED_EGRESS_IPS="" -v ...\worker-egress-firewall.sh:/usr/local/bin/worker-egress-firewall.sh:ro --entrypoint /bin/sh rtm-secondpc-backend:latest`):** Exited non-zero (`ERROR: iptables binary is missing; failing closed.`, `FAIL_CLOSED_OK:True`).
- **Target Update (`TargetService.update_target`):** `Updated target: 1f039895-bbc1-4cea-9e7c-5bdc69874205 Autto keys https://auttokeys.com`.

---

## 3. Remaining Blockers

1. **Worker Image Rebuild Required When Authorized:** Because `WORKER_ENABLED=false` and the worker was not started, `rtm-secondpc-worker:latest` has not been rebuilt yet from the updated `backend/Dockerfile`. When explicitly authorized to start the worker, include `--build` (`docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml -f deploy/docker-compose.secondpc.egress.yml --profile worker up -d --build worker`).
2. **Explicit Operator Authorization Required:** `WORKER_ENABLED=false` remains enforced until you explicitly authorize starting the worker and dispatching the run.
