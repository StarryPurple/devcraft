---
name: service-harness
description: "Wire rootless, auto-healing supervision for long-running bots, event consumers, and scheduled daemons across Linux hosts and unprivileged HPC/GPU containers: reuse native supervisors (systemd --user, user-space supervisord, process-compose) and enforce GPFS/NFS state separation, loop fault isolation, and non-blocking ingress queues."
---

# Rootless Service & Bot Harness (`service-harness`)

Supervise long-running bots, webhook/event-bus consumers, and periodic schedulers **without writing custom process managers or raw `nohup` loops**. Adapt starter templates to the host environment and enforce shared-filesystem safety.

## Shared Standards & Templates

- Starter configs (relative to this skill):
  - [references/systemd-user.service.tmpl](references/systemd-user.service.tmpl) — standard Linux hosts with user `systemd`
  - [references/supervisord-user.conf.tmpl](references/supervisord-user.conf.tmpl) — unprivileged containers / HPC pods without `systemd`
  - [references/process-compose.yaml.tmpl](references/process-compose.yaml.tmpl) — multi-process graphs needing readiness dependencies
- Pre-install tool disclosure: `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/docs/tooling-grill.md`
- Outbound bot/digest formatting: `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/broadcast-digest.md`

## Step 1 — Probe Environment & Pick a Native Supervisor

Run read-only checks before proposing configuration:

1. **Check init & existing supervisors**:
   - `systemctl --user status >/dev/null 2>&1` → **Path A: `systemd --user`** (+ check `loginctl show-user "$USER" -p Linger`).
   - Otherwise (containerized GPU/HPC environments where PID 1 is a container agent): check `command -v supervisord process-compose` plus non-PATH container locations (`/etc/aibox/bin/supervisord`, `~/.local/bin/supervisord`).
2. **Select the lightest native supervisor**:
   - **Path A (`systemd --user`)**: zero extra binaries; logs rotate natively via `journald`.
   - **Path B (User-space `supervisord`)**: preferred in Python/container environments; manages multi-process groups (`_bus` + `bot` + `daemon`), log rotation (`20MB × 5`), and single-command control (`supervisorctl -c <conf> status|restart <group>:*`). If absent, disclose `uv tool install supervisor` per `tooling-grill.md`.
   - **Path C (`process-compose`)**: choose when strict startup ordering (`depends_on` + readiness probes) or an HTTP health API is required (`process-compose up -D`).
3. **Check filesystem mount type** (`df -T <state_dir>`): identify whether `<state_dir>` sits on a parallel/network filesystem (`gpfs`, `nfs`, `lustre`, `ceph`, `9p`, `fuse`).

## Step 2 — Enforce the Four Daemon Hardening Invariants

Audit the target service code and runtime config against all four failure modes before starting:

1. **Node-Local IPC & SQLite vs. Shared-Filesystem Persistence**:
   - Place Unix domain sockets (`supervisor.sock`), `.pid` files, `fcntl.flock` locks, and transient scratch payload folders strictly on **node-local `/tmp/svc-$(id -u)-<service>/`**—validated race-safely before supervisor launch (`install -d -m 0700 "$SVC_RUNTIME_DIR" && [ ! -L "$SVC_RUNTIME_DIR" ] && [ -O "$SVC_RUNTIME_DIR" ]`) and never relying on `$USER` (often unset in containers) or GPFS/NFS paths.
   - Clean temporary request/payload files in a `finally` block so shared directories never accumulate millions of stale directory entries.
   - **Never run SQLite `journal_mode=WAL` directly on GPFS/NFS/Lustre** (`-shm` mmap coherence is unsupported across network filesystems even with application leases and risks database corruption when a CLI reader runs on another pod). Keep live SQLite state on node-local storage with periodic `.backup` snapshots or append-only JSONL replication to shared storage (or use a networked database; if single-host shared-FS SQLite is unavoidable, pin to one host and use `DELETE`/`TRUNCATE` journaling, never `WAL`).
2. **Per-Tick Exception Isolation**:
   - Wrap every scheduled job inside `while not stop:` in its own `try ... except Exception:` block that logs structured diagnostics and advances backoff watermarks. One transient API or disk error must never terminate the scheduler process.
3. **Non-Blocking Ingress Queue (Zero Head-of-Line Blocking)**:
   - Decouple chat/event-stream consumption from slow (`10–90s`) LLM/CLI invocations using a bounded queue + worker pool (serializing turns per `session_key` while allowing fast `0ms` status commands and parallel sessions to proceed immediately).
4. **Zero `/dev/null` Sidecars & Process-Group Cleanup**:
   - Every companion process (e.g., `lark-cli event _bus`, tunnel, or relay) must be declared as a supervised program with rotated stdout/stderr logs and `stopasgroup=true` / `killasgroup=true` (`KillMode=control-group` in `systemd`).
