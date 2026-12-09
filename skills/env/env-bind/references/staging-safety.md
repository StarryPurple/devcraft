# Staging and Binding Safety Rules (`env-bind`)

Apply these rules whenever probing local environments, staging remote artifacts, or writing machine-local profiles.

## Secret boundary (non-negotiable)

- **Never read secret values into agent context**: do not run `cat .env`, `head .env`, `env`, `printenv`, `set -x`, or `grep` over secret-bearing files.
- **Check presence by exit code or parser status**: test ambient variables with `[ -n "${VAR:-}" ]` and test dotenv keys through the repository's data-only parser emitting only `{resource_id, status_code}`.
- **Never pass secrets as CLI arguments**: process listings (`ps`) expose command-line arguments to other users on shared lab servers and HPC nodes.
- **Never commit secrets or private endpoints**: verify `git check-ignore` and `git ls-files` on every bound `.env` file and `.devcraft/` before finishing.

## HTTPS mirror staging rules

- Confirm the destination cache directory and URL with the collaborator before downloading.
- Never embed credentials in URLs saved to `.config/devcraft.toml` or `[staging.<id>]`; rely on netrc/auth headers or local credentials outside tracked files.
- Stage into a unique temporary file or directory on the **same filesystem** as the target path, verify expected `markers` and any contract `sha256` digest, and publish via atomic rename (`mv` / `os.replace`).
- Treat `markers` (such as `config.json`) as layout checks only—not cryptographic authenticity.

## SSH (`host:/path`) staging rules

- Never dump `~/.ssh/config` or private key paths into agent context, and never run unsolicited SSH probes during discovery.
- Ask the collaborator to confirm the exact `host:/path`, local destination directory, and transfer method (`rsync` copy to local/scratch vs. user-managed `sshfs` mount).
- Never disable SSH host-key verification (`StrictHostKeyChecking=no` is forbidden).
- Quote remote arguments defensively and stage transfers into a temporary sibling directory before atomic rename into the final path.
- **Avoid redundant SHA-256 over SSH `rsync`**: SSH AEAD protects in-flight wire integrity, and `rsync` already validates each transferred file end-to-end before atomic rename. Do not run ad-hoc dual-end `sha256sum` or `rsync -c` (`--checksum`) on routine SSH syncs or large files on GPFS/Lustre/NFS—reserve `sha256` verification for contracts with an explicit `sha256` pin (`verify_hash = true` / `--verify-hash`) or raw non-verifying streams (`scp` / pipe) when `rsync` is unavailable. For high-value checkpoints or datasets needing at-rest bit-rot checks, write a sidecar digest once at creation time (preferring `b3sum` or `xxh128sum`) instead of re-hashing both ends on every transfer.

## Shared `$HOME` and HPC profile rules

- Use explicit named profiles (`.devcraft/profiles/<name>.toml`) selected via `DEVCRAFT_ENV_PROFILE=<name>` or `--profile <name>`.
- Never create a mutable `.devcraft/current` symlink and never auto-switch profiles by `hostname`.
- Enforce `0700` directory permissions on `.devcraft/` and `.devcraft/profiles/`, and `0600` permissions on profile files. Reject symlinked destination files before writing.
- Write via temporary sibling file + `fsync` + atomic rename.
