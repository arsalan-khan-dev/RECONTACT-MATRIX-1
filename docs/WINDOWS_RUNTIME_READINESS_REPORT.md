# Windows Runtime Readiness Report

## Executive summary

Docker Desktop is installed but is not running. The available evidence does not establish one definitive startup failure. Windows reports no firmware virtualization, VM monitor extensions, or SLAT through processor properties, even though Windows also reports that a hypervisor is present. WSL2 is installed and its `docker-desktop` distribution is registered but Stopped. This evidence does not establish whether the processor indicators reflect firmware configuration, a virtualized host, or another reporting limitation.

WSL is installed and configured for version 2, with a reported kernel version. Windows optional-feature states could not be queried because DISM returned exit code 740 (elevation required). Docker logs are older than this assessment and contain no targeted startup/prerequisite signature in the scanned log tails.

**Readiness: blocked pending virtualization and Windows feature verification.** The system has adequate-looking RAM and disk headroom, but Docker stack compatibility cannot be confirmed until the virtualization prerequisites are resolved. No Docker startup, service change, database access, or system configuration change was performed.

## Scope and safety

- Read-only inspection only; no BIOS/UEFI, Windows feature, registry, service, Docker, or WSL changes were made.
- Docker Desktop was not started. No containers, images, volumes, or databases were modified.
- The Docker daemon was unavailable, so container state could not be enumerated.
- Docker log contents and settings values that could contain sensitive data were not emitted. The project `.env` was not read.

## Confirmed environment facts

| Area | Observation |
|---|---|
| Windows | Windows 10 Pro, 22H2, build 19045, 64-bit |
| Memory | 11.98 GiB total; 4.57 GiB free at inspection |
| Disk | 324.15 GiB free on C: at inspection |
| CPU | 4 cores; 37% reported load at the single inspection snapshot |
| Docker Desktop | Installed, version 4.101.0.247714 |
| Docker service | `com.docker.service` is Stopped; startup type is Manual |
| Docker processes | No Docker Desktop/backend processes were running |
| Supporting services | `vmcompute`, `vmms`, HNS, and `WslService` were Running; legacy `LxssManager` was Stopped |
| Docker context | `desktop-linux` is the current context; the `default` context is also listed |
| Docker daemon | Container listing was unavailable because the daemon did not respond |

Resource figures are point-in-time observations and can vary. They do not prove that the configured Docker resource limits or workload requirements are satisfied.

## Hardware virtualization and Hyper-V

### Confirmed telemetry

- `Win32_Processor` reported `VirtualizationFirmwareEnabled=False`.
- `Win32_Processor` reported `VMMonitorModeExtensions=False`.
- `Win32_Processor` reported `SecondLevelAddressTranslationExtensions=False` (SLAT).
- `Win32_ComputerSystem` reported `HypervisorPresent=True`.
- `systeminfo` stated that a hypervisor had been detected and therefore did not display the usual Hyper-V requirement details.

### Interpretation and limits

These indicators are inconsistent: Windows detects a hypervisor, while the processor properties do not expose firmware virtualization, VM monitor extensions, or SLAT. This is consistent with a virtualized environment where nested virtualization may not be exposed, but it does not prove that this is the cause. The operating system cannot establish the host machine's BIOS/UEFI setting from this inspection.

DISM queries for `VirtualMachinePlatform`, `Microsoft-Windows-Subsystem-Linux`, and `Microsoft-Hyper-V-All` each returned exit code 740. Their enabled/disabled states are therefore **unknown**, not confirmed disabled. An elevated, read-only query is required to determine the feature states.

**Hyper-V readiness: unconfirmed.** The reported telemetry is insufficient to confirm that the required virtualization capabilities are available to Docker Desktop.

## WSL2 readiness

### Confirmed

- The Windows Subsystem for Linux package is present, version 3.0.5.0.
- `wsl --status` reported default version 2.
- `wsl --version` reported WSL version 3.0.5.0 and kernel version 6.18.58.1-1.
- `WslService` was Running.
- `wsl --list --verbose` reported the `docker-desktop` distribution as Stopped, version 2.

### Assessment

The WSL2 runtime and kernel are present, and Docker's managed distribution is registered. Since that distribution is Stopped, this inspection did not verify a running WSL2 guest. WSL2 readiness is therefore **partial**, not fully verified.

An independent read-only check reported a different kernel version (6.1.58.1-1); a subsequent direct query returned 6.18.58.1-1. The discrepancy was not resolved, so the exact kernel version should be rechecked when convenient.

## Docker Desktop diagnostics

- The current Docker context is `desktop-linux`, but Docker commands requiring a live daemon could not query containers.
- Docker Desktop's settings file exists. Only non-sensitive metadata was inspected; no credentials or private setting values were exposed.
- Seventeen Docker log files were found. The newest inspected log timestamp was 2026-12-10 13:39 UTC, preceding this assessment.
- A redacted scan of the available log tails found no targeted matches for WSL prerequisite failures, virtualization prerequisite failures, startup-failure phrases, virtual-switch failure phrases, or permission failures. This is not proof that the logs contain no relevant issue: the logs are stale, and raw messages were intentionally not displayed.
- A prior read-only Windows event-log inspection observed six Hyper-V virtual-switch Event ID 32 entries. These may indicate a virtual-switch operation problem, but they do not establish that the switch errors caused Docker Desktop's current state.

### Startup blocker conclusion

**The exact Docker Desktop startup blocker is not confirmed.** Docker being stopped is observed, not a diagnosis. The most significant unresolved prerequisite is virtualization capability exposure to Windows (particularly if Windows runs inside a VM). The registered `docker-desktop` distribution is Stopped, and Windows feature states are unavailable without elevation. The logs inspected do not identify a definitive cause.

## Required checks and safe recovery recommendations

These are recommendations only; no changes were made:

1. Determine whether Windows is running on bare metal or inside a virtual machine. If it is a VM, have the host administrator verify that nested virtualization is exposed. If it is bare metal, have an authorized administrator verify the firmware virtualization setting.
2. From an elevated PowerShell session, query the state of `VirtualMachinePlatform` and `Microsoft-Windows-Subsystem-Linux`. Do not enable or disable features until their current states and the intended Docker backend are confirmed.
3. Confirm WSL2 launch readiness under the authorized account without unregistering, resetting, or modifying the existing Stopped `docker-desktop` distribution.
4. Review the current Docker Desktop startup logs after a user-authorized startup attempt if the prerequisite checks are satisfactory. The existing logs are not current enough to establish the present failure.
5. Do not start Docker Desktop until its potential automatic startup of existing workloads is acceptable. The daemon was unavailable, so this inspection could not verify whether any containers are configured to auto-start.
6. Preserve Docker data. No reset, cleanup, volume/image deletion, or database operation is recommended or was performed.

## Can this environment support the ReconTact Matrix Docker stack?

Windows 10 Pro 22H2, available disk, and observed RAM do not by themselves rule out the stack. However, the current host/guest virtualization capability and Windows optional-feature states are not confirmed, and the registered Docker WSL distribution is Stopped. Therefore, support for the Docker stack is **not yet verified**. Reassess after an authorized administrator confirms virtualization exposure and the required Windows feature states.

## Unavailable or unverified checks

- Actual BIOS/UEFI settings and host-level virtualization configuration.
- Enabled/disabled state of Windows virtualization optional features (DISM required elevation).
- A real WSL2 distribution launch from the currently stopped `docker-desktop` distribution.
- Docker daemon health and existing container/autostart state.
- The current cause of Docker Desktop's startup failure; the available logs are stale and have no decisive targeted signature.
- Full Docker stack startup or application/database acceptance tests.
