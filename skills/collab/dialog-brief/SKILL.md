---
name: dialog-brief
description: "Explicitly author a structured human-facing briefing, push digest (alert / daily pulse / weekly digest / 日报 / 周报), or standalone technical/research report (实验/诊断/根因报告): route to the matching communication protocol, lead with the direct verdict, and separate live-verified facts from unexecuted hypotheses. Invoke manually for sign-offs, digests, or standalone reports."
disable-model-invocation: true
---

# Decision Briefing, Push Digest & Technical Report (`dialog-brief`)

Resolve shared protocol files from `DEVCRAFT_ROOT="${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}"` and route the request to the matching human-facing surface (distinct from `prose-standard`, which governs committed repository documentation):

| Request Type | Governing Protocol | Use When |
| :--- | :--- | :--- |
| **1-on-1 Sign-Off / Handoff** | `$DEVCRAFT_ROOT/protocols/communication/human-reporting.md` | Interactive milestone sign-off, PR verdict, or session handoff. |
| **Push Alert / Daily Pulse / Weekly Digest / Radar** | `$DEVCRAFT_ROOT/protocols/communication/broadcast-digest.md` | Asynchronous chat/bot updates (`Archetype A/B/C/D`, 日报, 组会周报, 论文雷达). |
| **Standalone Technical / Research Report** | `$DEVCRAFT_ROOT/protocols/communication/technical-report.md` | Advisor progress report, experiment ablation, benchmark comparison, or root-cause audit requiring tables, methods, and limitations. |

## Default 1-on-1 Sign-Off Sections (`human-reporting.md`; localize headings to target language)

1. **Verdict / Current State**: 1–2 sentences stating the decision recommendation or completion status (unmodified on the expected side).
2. **Verified Scope**: substantive behavioral/functional verification boundary and key completed deliverables with semantic links (omit passing format/lint/hygiene/budget gates, routine exit codes, file counts, and per-test passed tallies; reserve exact counts or gate details for failures/skips, explicit audits, or benchmark results).
3. **Unverified / Assumed Scope** *(omit if none apply)*: material static inferences, environment/permission blocks, skipped expected verification, or deferred items from an agreed plan—omit defensive lists of unrelated untouched files.
4. **Trade-Offs & Rejected Options** *(when choosing a design)*: `Option | Verdict | Concrete Failure Mode / Cost`.
5. **Open Human Decisions** *(omit if none)*: exact decision needed next.

When the request matches **Push Digest** or **Standalone Technical / Research Report**, follow the exact required sections, cursor/coverage rules, and EN/ZH token caps defined in the routed protocol file above instead of collapsing the output into a session sign-off.
