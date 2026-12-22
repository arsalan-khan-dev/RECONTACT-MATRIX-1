# Docker Startup Root-Cause Report

## Verdict

**PARTIALLY DIAGNOSED — no root cause is confirmed.** Docker Desktop is installed but stopped. Windows exposes contradictory virtualization indicators, and Windows optional-feature states could not be queried without elevation. WSL2 and Docker's managed WSL distribution are present, but the distribution is Stopped. The available Docker logs do not establish a definitive failure signature.

## Scope and safety

- Investigation was read-only. Docker and Windows services were not started or stopped; no BIOS/UEFI, registry, Windows feature, WSL, Docker, or environment configuration was modified.
- No database was created, reset, migrated, or contacted. Development and acceptance databases were not used.
- `.env` contents, credentials, connection strings, and raw Docker log messages were not displayed or inspected.
- Docker was not started. The unavailable daemon prevented checking the current container/autostart state.

## Confirmed facts

### Windows and virtualization indicators

- Windows 10 Pro, 22H2, build 19045, 64-bit.
- `Win32_Processor` reported `VirtualizationFirmwareEnabled=False`, `VMMonitorModeExtensions=False`, and `SecondLevelAddressTranslationExtensions=False` (SLAT).
- `Win32_ComputerSystem` reported `HypervisorPresent=True`; `systeminfo` said a hypervisor was detected and omitted the usual Hyper-V requirement details.
- These signals conflict. They establish what Windows exposed to these queries, but not the physical BIOS/UEFI setting or the host hypervisor's nested-virtualization configuration.
- DISM queries for `VirtualMachinePlatform`, `Microsoft-Windows-Subsystem-Linux`, and `Microsoft-Hyper-V-All` returned exit code 740. Their enabled/disabled states remain unknown. No elevation was attempted.

### WSL2

- WSL package version 3.0.5.0 is installed; `wsl --status` reported default version 2.
- `wsl --version` reported kernel version 6.18.58.1-1; `wsl --status` reported default version 2.
- `WslService` was Running. `wsl --list --verbose` reported the `docker-desktop` distribution as Stopped, version 2.
- Thus, WSL2 components and Docker's managed distribution are present, but a running WSL2 guest was not verified.
- A delegated read-only check also found the `docker-desktop` distribution Stopped but reported kernel version 6.1.58.1-1. A subsequent direct query returned 6.18.58.1-1; the version discrepancy remains unresolved.

### Docker Desktop

- Docker Desktop 4.101.0.247714 is installed; `com.docker.service` was Stopped with Manual startup, and no Docker Desktop/backend processes were running.
- Supporting services `vmcompute`, HNS, and `WslService` were Running.
- `desktop-linux` was the current Docker context. A live daemon was unavailable, so container state could not be enumerated.
- Docker settings metadata was inspected without exposing private values; no configuration setting was established as the cause.
- Seventeen Docker log files were present. The newest was modified 2026-12-10 13:39 UTC, before this assessment. A redacted scan found no targeted WSL/virtualization prerequisite, startup-failure, virtual-switch-failure, or permission-failure signature in the scanned log tails. The logs are stale and do not prove the absence of an issue.
- Earlier read-only diagnostics observed six Hyper-V virtual-switch Event ID 32 entries. They may indicate a switch-operation issue, but no evidence ties them to Docker Desktop's stopped state. A fresh event-channel enumeration in this investigation did not return usable data; the failure reason was not established.

### Resources

- 11.98 GiB RAM total, 4.57 GiB free; 324.15 GiB free on C:; 4 CPU cores.
- CPU load was 37% at one point-in-time query. Resource figures vary and do not establish Docker's configured limits.

## Cause assessment

| Candidate | Evidence | Assessment |
|---|---|---|
| Firmware virtualization unavailable to Windows | Processor telemetry reports false, but Windows also detects a hypervisor; BIOS/UEFI was not inspected | **Unconfirmed**; could reflect firmware state, virtualization-layer exposure, or reporting behavior |
| Hyper-V/WSL Windows features disabled | DISM returned 740 before feature states could be read | **Unknown**; diagnostic elevation is required |
| WSL2 unavailable | WSL package, default version 2, kernel, and stopped `docker-desktop` distribution are reported | Runtime present; actual running distribution **unverified** |
| Docker configuration error | Settings file exists and `desktop-linux` is selected; no decisive setting identified | **Not supported by current evidence** |
| Docker startup failure in logs | Logs predate this assessment and contain no targeted signature in the scanned tails | **No reliable signature found** |
| Insufficient diagnostic permissions | DISM feature queries require elevation; event-channel query also did not return usable data | **Confirmed diagnostic limitation**, not itself a confirmed Docker cause |
| Resource shortage | Available memory and disk were observed as above | No current evidence that this is the primary blocker |

The strongest unresolved areas are the contradictory virtualization indicators and the unverified Windows feature states. An earlier query reported no WSL distributions; a subsequent sanitized direct query confirmed the `docker-desktop` distribution is present and Stopped. The reason for the conflicting query results was not established. Neither virtualization exposure nor feature state is confirmed as the startup cause. The stopped service/process state is an observation, not an explanation.

## PostgreSQL acceptance testing without Docker

The repository's acceptance tests require a verified isolated PostgreSQL target; replacing PostgreSQL with SQLite would not constitute equivalent acceptance coverage. The independent read-only environment check found no PostgreSQL binaries on PATH or in standard install directories, no PostgreSQL service or process, and no listener on port 5432. The test URL was unset in that process. No safe non-Docker test route is currently provisioned.

Static inspection found that the PostgreSQL fixture skips when `TEST_DATABASE_URL` is unset. When configured, it validates the required isolated database name and connects before running the PostgreSQL tests. The default fallback uses the Compose hostname `postgres`; the repository's CI provisions PostgreSQL using Docker, and the acceptance Compose file expects an externally supplied database URL. No tests or database clients were run. Until a separately provisioned isolated target is available and can be verified, PostgreSQL-dependent tests must remain pending. Do not substitute the development database.

## Missing information and permissions

- Physical firmware virtualization state and whether this Windows instance is itself a VM.
- Whether nested virtualization is exposed by the host hypervisor.
- Enabled/disabled status of the Windows virtualization optional features (DISM exit 740).
- A successful launch of the Stopped `docker-desktop` WSL2 distribution.
- Current Docker startup logs from an authorized attempt and live daemon/container state.
- Fresh Hyper-V/Docker event-channel evidence; the current event-channel query did not yield usable data.
- A confirmed isolated PostgreSQL acceptance server/database that can be used without touching development data.

## Safest recommendations

1. Ask the machine or VM host administrator to establish whether Windows is bare metal or a guest. If it is a guest, verify nested virtualization is exposed; if bare metal, have an authorized administrator verify firmware virtualization settings.
2. Have an administrator perform **read-only** elevated queries of `VirtualMachinePlatform` and `Microsoft-Windows-Subsystem-Linux` before changing features.
3. Confirm WSL distribution readiness without unregistering, resetting, or modifying existing distributions.
4. Do not start Docker until the owner accepts the possibility that configured containers may auto-start. The current daemon is unavailable, so this investigation could not verify that risk.
5. If recovery is authorized after prerequisites are confirmed, use only non-destructive startup/configuration checks. Do not reset Docker Desktop or delete containers, images, or volumes.
6. For PostgreSQL tests, provision or identify an isolated acceptance target and verify its identity before configuring test settings. Never use the development database as a substitute.

## Data safety and recoverability

Docker may be recoverable through non-destructive host/feature corrections, but recovery without data risk cannot be guaranteed from the current evidence: container state and auto-start behavior could not be inspected while the daemon was down. No data-risking action was taken. Avoid reset/cleanup operations; first preserve Docker data and establish what workloads would start.

Isolated PostgreSQL acceptance tests **cannot proceed safely without Docker in the current environment**: no local PostgreSQL server or isolated target is provisioned. They could proceed without Docker if a separate, verifiably isolated PostgreSQL acceptance target were provisioned, but none was identified, and no database connection was attempted.

## Final verdict

**PARTIALLY DIAGNOSED** — virtualization exposure and feature-state checks are the leading unresolved areas, but available evidence does not support declaring either one the confirmed Docker startup root cause.
