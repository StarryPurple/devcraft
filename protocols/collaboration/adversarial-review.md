# Cross-Model Adversarial Review & Delegation Protocol

Provider-agnostic role contract for multi-agent coding and design verification. Bind abstract roles to concrete models/providers in your orchestrator (e.g., `herdr`, CLI flags), never inside this protocol.

## Roles (Decoupled From Vendor Names)

- **Primary Architect / Orchestrator**: holds full conversation context and global repository constraints; owns cross-file design, documentation, final diff review, and all Git mutations (`commit` / `push`).
- **Bounded Implementer (Optional)**: executes well-scoped, independently testable implementation or test-writing tasks in an isolated repository or `git worktree` under an explicit file allowlist and verification command; never runs `git commit` or `git push`.
- **Adversarial Reviewer (Read-Only, Cross-Model)**: a **different model family** running in a clean, read-only context with only the spec/brief and diff—no prior builder reasoning chain.
- **Second-Pass Auditor**: the Primary Architect filters every external reviewer or worker output before accepting it, separating genuine hard bugs from localized, short-sighted, or over-defensive work.

## Hard Rules

1. **Never same-model maker + checker**: the model family that authored a non-trivial design or patch must not be its sole reviewer.
2. **Skip delegation when coordination tax exceeds work**: do not dispatch small (<~50-line) or tightly coupled cross-file edits to an external worker; implement directly and use the cross-model agent purely for read-only diff review.
3. **Isolation & fan-out ceiling**: never run two mutating workers in the same working tree; isolate concurrent workers by distinct repository or `git worktree`, and cap active mutating workers at **2–3**.
4. **Anti-pathology handoff contract**: every mutating worker dispatch must explicitly specify:
   - **Global context & Non-Goals** (counter short-sightedness): team scale, frozen environment constraints, and explicit out-of-scope files/refactors.
   - **Upstream/Downstream scan before editing** (counter tunnel vision): require searching callers, importers, and tests across sibling modules before changing any signature or behavior.
   - **Root-cause purity / anti-over-defensive rule** (counter defensive bloat): forbid broad `try/except` swallowing, silent fallbacks, redundant contract-guaranteed checks, or local patch-workarounds; fix root causes cleanly.
   - **Writable file allowlist & evidence-based verification**: restrict edits to named paths, forbid `git commit`/`git push`, and require exact command outputs plus `git diff --stat`.
5. **Cap review/fix loops at 2 iterations**: if a worker fails verification twice consecutively or reviewer/builder deadlock, halt delegation and let the Primary Architect finish directly or escalate to the human.
6. **Audit before adopting**:
   - **For reviewer findings**, classify each point into **Adopt** (verified bug/contract break), **Reframe** (real risk with over-engineered fix), or **Reject** (unverified assumption, enterprise boilerplate, or local-only optimization).
   - **For worker diffs**, inspect every hunk for unnecessary defensive branches, unintended edits outside the allowlist, and cross-module regressions before running final gates and committing.
