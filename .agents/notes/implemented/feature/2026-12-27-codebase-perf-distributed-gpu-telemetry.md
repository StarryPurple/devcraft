# Agent Note: Upgrade codebase-perf for distributed GPU efficiency telemetry

Status: implemented

## Problem

`skills/codebase/codebase-perf/` originally evaluated GPU workloads primarily through single-node `perf_run.py` wall time and `nvidia-smi` `GPU-Util`. While `SKILL.md` noted that `GPU-Util` is diagnostic rather than a standalone pass gate, three recurring distributed-training failure modes remained unaddressed across agents authoring or tuning multi-GPU training scripts:

1. **False-full `GPU-Util` under NCCL spin-wait polling**: In multi-GPU DDP training, when one rank stalls in data loading or video decoding, peer ranks wait inside `AllReduce` whose polling kernels (`waitPeer`) keep NVML `utilization.gpu` at `85–95%+` even while SM/Tensor Core compute collapses (`SM Active` itself also counts stalled/waiting warps, while `Tensor Active` tracks tensor-pipe active cycles).
2. **Rank-0-only `data_wait` blind spot and naive per-step collective risk**: Logging `data_wait` exclusively on rank 0 hides peer-rank straggler stalls inside rank 0's `AllReduce` timing, whereas inserting unconditional per-step blocking `all_reduce(MAX)` barriers conflicts with hot-loop de-synchronization, amplifies pipeline bubbles, and risks collective deadlocks on uneven inputs (`DDP join()`) or divergent eval/checkpoint phases.
3. **Missing hardware-grounded MFU and inconsistent tuning attribution**: Agents rarely instrument PaLM §4.1 + Appendix B effective model FLOPs utilization (`100 × F_effective_global / (elapsed_s × Σ dense_peak_FLOPs_per_s)`, excluding activation recomputation FLOPs while keeping recomputation wall time) or pair throughput verdicts with steady-state `step_s` tail diagnostics (`mean`, `median`, `p95`, sample count `n`) and clean A/B attribution.

Field observation motivating this upgrade (multi-GPU VLA pretraining in `HarmonicLab` / `harmonic-vla`, 2026-12): an 8-GPU mixed-source run reported `86.4–87.0%` NVML `GPU-Util` while `SM Active` was `17.8–19.2%`, `Tensor Active` was `5.6–6.1%`, and `>5s` straggler steps dominated wall time with rank-0 `data_wait` remaining `<= 1s` on ~7/8 of those steps because peer ranks stalled inside online multi-view video decode.

## Decision

Extend `skills/codebase/codebase-perf/SKILL.md`, `skills/codebase/codebase-perf/references/anti-patterns.md`, and `templates/codebase/benchmark-contract.md.tmpl` with provider-agnostic distributed GPU efficiency invariants while keeping `scripts/perf_run.py` zero-dependency and interface-stable and keeping cluster-specific APIs strictly in downstream repo `AGENTS.md`:

1. **Diagnostic metric hierarchy & MFU formula (`SKILL.md` Step 3)**:
   - Escalate `NVML GPU-Util` (coarse presence only) → `SM Active` (includes waiting warps) → `Tensor Active` (optional) → **MFU** (`100 × F_effective_global / (elapsed_s × Σ dense_peak_FLOPs_per_s)` per PaLM §4.1 + Appendix B, counting effective forward+backward FLOPs including attention and active-MoE terms, excluding recomputation FLOPs while keeping recomputation time in `elapsed_s`, using SKU- and compute-dtype-matched dense non-sparse hardware peak summed across active GPUs; omit/`None` when unverified; never substitute SM/Tensor Active for MFU).
   - Refine `>= 95%` GPU activity wording to apply only to attributable steady-state compute phases verified alongside throughput, explicitly noting that `perf_run.py` reports device-wide `nvidia-smi` presence only so high `GPU-Util` with lagging throughput still requires profiling.
2. **Gated distributed training telemetry baseline (`SKILL.md` Step 3 & `benchmark-contract.md.tmpl`)**:
   - Scope strictly to multi-rank GPU training so trivial and non-GPU scripts retain zero-bloat skip-gating.
   - Buffer per-step host `data_wait` and optimizer-step `step_s` locally on data-loading ranks; batch element-wise `MAX` across the matching DP group at a shared, phase-guarded logging boundary (or reduce asynchronously / align offline) and preserve straggler rank identity (`argmax`/timeline) because `MAX(data_wait)` and `MAX(step_s)` can come from different ranks.
   - Evaluate steady-state `step_s` (`mean`, `median`, `p95`, sample count `n`) over a fixed post-warmup window excluding warmup, eval, and checkpoint steps (bucketing variable sequence/frame lengths), treating `mean / median > 1.3` as an investigation trigger rather than a hard pass/fail gate.
   - Log steady-state metrics and verified finite MFU on global rank 0 at a fixed post-warmup cadence, supplying SKU dense peak TFLOPS via read-only runtime telemetry metadata/env/CLI without mutating frozen checkpoint/resume configs.
   - Prefer single-variable A/B optimization iterations on identical workloads (fixed global batch, input distribution, hardware, numerical parity), explicitly declaring joint attribution when coupled levers must land together.
3. **Distributed GPU anti-patterns (`references/anti-patterns.md`)**:
   - Add table rows covering DDP rank-0 `data_wait` blindness & NCCL spin-poll, synchronous checkpoint stalls (`~1%` steady-state wall-clock gap investigation trigger plus async snapshot consistency/RAM/error/recovery guardrails), and unverified/sparse-inflated MFU hygiene.
   - Clarify `nvidia-smi dmon` spin-poll caveats in the profiling recipe block.

## Consequences

- **Positive**: Multi-GPU training agents across Claude Code, Codex, Antigravity, and `dsh` get portable, vendor-agnostic guardrails against NCCL spin-poll false-high `GPU-Util`, rank-0 straggler blindness, per-step collective deadlocks, and sparse-inflated MFU without coupling `devcraft` to any cloud monitoring API or host daemon.
- **Trade-off**: `perf_run.py` remains single-node and zero-dependency (`nvidia-smi` device-wide presence only), so it still emits no warning during NCCL spin-poll; operators and agents rely on the documented escalation rule (`SKILL.md` Step 3) to profile high-`GPU-Util` / low-throughput runs via `torch.profiler`, `nsys`, or host hardware counters.
- **Hygiene**: Vendor API names and downstream repository identifiers (`HarmonicLab` / `harmonic-vla`) remain confined to this Agent Note and never enter distributable skill or template prose.

## Alternatives considered

- **Keep all rules only in downstream repo `AGENTS.md`**: Rejected because every new multi-GPU training repo re-discovers the same NCCL spin-poll `GPU-Util` trap, rank-0 `data_wait` blind spot, and missing dense-peak MFU hygiene.
- **Unconditional per-step `all_reduce(MAX)` and hardcoded literal log format (`mfu_pct={mfu_pct:.2f}`)**: Rejected after cold heterogeneous council review (`codex_astra` + `dsh_flash`) showed per-step blocking collectives conflict with hot-loop de-synchronization, risk `DDP join()` / divergent-phase deadlocks, and over-constrain downstream log schemas.
- **Embed cloud-specific monitoring APIs or require `dcgmi`/DCGM in `perf_run.py`**: Rejected to preserve `devcraft`'s vendor-agnostic posture and `perf_run.py`'s zero-dependency portability across hosts without DCGM daemons.
