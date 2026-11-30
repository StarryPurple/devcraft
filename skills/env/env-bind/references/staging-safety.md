# Staging and Binding Safety Rules (`env-bind`)

Apply these rules whenever probing local environments, staging remote artifacts, or writing machine-local profiles.

## Secret boundary (non-negotiable)

- **Never read secret values into agent context**: do not run `cat .env`, `head .env`, `env`, `printenv`, `set -x`, or `grep` over secret-bearing files.
- **Check presence by exit code or parser status**: test ambient variables with `[ -n "${VAR:-}" ]` and test dotenv keys through the repository's data-only parser emitting only `{resource_id, status_code}`.
- **Never pass secrets as CLI arguments**: process listings (`ps`) expose command-line arguments to other users on shared lab servers and HPC nodes.
- **Never commit secrets or private endpoints**: verify `git check-ignore` and `git ls-files` on every bound `.env` file and `.better-env/` before finishing.

## HTTPS mirror staging rules

- Confirm the destination cache directory and URL with the collaborator before downloading.
- Never embed credentials in URLs saved to `env-contract.toml` or `[staging.<id>]`; rely on netrc/auth headers or local credentials outside tracked files.
- Stage into a unique temporary file or directory on the **same filesystem** as the target path, verify expected `markers` and any contract `sha256` digest, and publish via atomic rename (`mv` / `os.replace`) so concurrent jobs never observe partial downloads.
- Treat `markers` (such as `config.json`) as layout checks only—not cryptographic authenticity. Models or datasets that trigger code execution remain an explicit user trust decision.

## SSH (`host:/path`) staging rules

- Never dump `~/.ssh/config` or private key paths into agent context, and never run unsolicited SSH probes during discovery.
- Ask the collaborator to confirm the exact `host:/path`, local destination directory, and transfer method (`rsync` copy to local/scratch vs. user-managed `sshfs` mount).
- Never disable SSH host-key verification (`StrictHostKeyChecking=no` is forbidden).
- Quote remote arguments defensively and stage transfers into a temporary sibling directory before atomic rename into the final path.
- Warn collaborators using `sshfs` about stale mount handles and compute-node visibility on SLURM clusters; prefer staged `rsync` into shared scratch or per-node local NVMe for batch jobs.

## Shared `$HOME` and HPC profile rules

- Use explicit named profiles (`.better-env/profiles/<name>.toml`) selected via `BETTER_ENV_PROFILE=<name>` or `--profile <name>`.
- Never create a mutable `.better-env/current` symlink (concurrent jobs across nodes race on it) and never auto-switch profiles by `hostname` (login nodes and compute nodes have different hostnames).
- Enforce `0700` directory permissions on `.better-env/` and `.better-env/profiles/`, and `0600` permissions on profile files. Reject symlinked destination files before writing.
- Write via temporary sibling file + `fsync` + atomic rename.
