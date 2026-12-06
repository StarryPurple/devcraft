---
name: lit-scout
description: "Cross-CLI scientific literature and open-source implementation scout for AI/ML/systems research: orchestrate native CLIs (s2, hf, gh) with a zero-dependency stdlib fallback for arXiv, Hugging Face Papers, citation snowballing, code-reality checks, and anti-hallucination ID verification."
---

# Literature & Implementation Scout (`lit-scout`)

Discover, filter, and verify academic papers and open-source implementations across Claude Code, Codex, Antigravity, and headless research bots without vendor lock-in or heavy Python dependencies.

## Shared Assets & Fallback Script

Resolve shared `devcraft` assets via `DEVCRAFT_ROOT="${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}"`:
- Built-in stdlib keyless helper: `"$DEVCRAFT_ROOT/skills/research/lit-scout/scripts/lit_query.py"` (or `./scripts/lit_query.py` relative to this skill directory).
- Optional CLI install policy: `$DEVCRAFT_ROOT/docs/tooling-grill.md`.
- Digest formatting standard: `$DEVCRAFT_ROOT/protocols/communication/broadcast-digest.md` (`Archetype D`).

## Step 1 — Probe Native CLIs First (Reuse Before Fallback)

Run a fast read-only check (`command -v s2 hf gh`) and check whether `[ -n "${S2_API_KEY:-}" ]` (never print secret values):

| Capability | Preferred Native CLI (when available) | Keyless Built-in Fallback (`lit_query.py`) |
| :--- | :--- | :--- |
| **Citation graph & snowballing** | `s2 search "<q>" --year 2024-2026 --limit 15 --json` / `s2 citations ARXIV:<id> --limit 20 --json` / `s2 refs ARXIV:<id> --limit 20 --json` (`huggingface/s2-cli`, requires `S2_API_KEY`) | **Discovery-only fallback** (keyword/date search, no citation graph): `python3 <lit_query.py> arxiv --query "<q>" --max-results 10 --sort-by submittedDate`; disclose in plain language (or a unified closing note) that citation traversal was not run when `s2` is unavailable |
| **Community momentum & ML preprints** | `hf papers search "<q>" --limit 15 --format json` (`huggingface_hub` CLI) | `python3 <lit_query.py> hf-papers --query "<q>" --limit 15` or `--daily` |
| **Code implementation reality check** | `gh search repos "<paper-or-repo>" --limit 5 --json fullName,url,stargazersCount,updatedAt` | Inspect `github_repo` / `github_stars` returned by `hf-papers` + read repo `README.md` |
| **Citation anti-hallucination check** | `python3 <lit_query.py> verify <arXiv:ID or DOI>...` | Always available (arXiv + CrossRef + OpenAlex singleton lookup; exits `1` on missing IDs) |

If deep citation snowballing is requested frequently and `s2` is absent, disclose `uv tool install git+https://github.com/huggingface/s2-cli.git` per `tooling-grill.md` without blocking keyless execution.

## Step 2 — Four-Stage Research Workflow (`PaperQA2` / `Asta` Pattern)

1. **Redirect & Bound Context**: Always write search outputs to a unique per-invocation scratch file (e.g., `OUT="$(mktemp /tmp/lit_results.XXXXXX.json)"` or `.agents/scratch/lit_<slug>_<pid>.json`—never a shared fixed path) with `--limit` / `--max-results` between `10` and `25`. Never dump raw multi-paper JSON blobs directly into chat context.
2. **Bidirectional Snowballing** *(for literature reviews or baseline checks)*: Pick 1–2 anchor papers and inspect both forward citations ("who improved or refuted this recently?") and backward references ("which baseline invariants does it depend on?").
3. **Code Reality Check**: Never label a paper `[Code]` solely because a GitHub URL appears in its abstract. Verify whether the repository contains real model/training code versus an empty placeholder (`Coming soon`).
4. **Verify & Tag Evidence Depth**:
   - **Zero parametric fabrication**: Never cite a paper title, author list, venue/year, `arXiv ID`, `DOI`, or BibTeX entry from model memory without confirming `VERIFIED` via `lit_query.py verify` or live CLI JSON output.
   - **Explicit depth disclosure (plain language for humans)**: disclose clearly whether claims come from abstracts/metadata or full-text/code inspection. In human-facing Markdown digests, avoid stacked bracket badges (`[Abstract-Only] [Code Unverified]`) and avoid repeating script/API-key config boilerplate in every digest body—use plain language or a single unified closing note instead.
   - **Radar formatting**: When emitting a team or bot paper digest, format strictly with `Archetype D` in `$DEVCRAFT_ROOT/protocols/communication/broadcast-digest.md` (requiring a concrete `Why It Matters to <project_id>` line per entry).
