---
name: codebase-perf
description: "Design, profile, and verify compute-, batch-, I/O-, or GPU-heavy scripts and hot paths so agents consider algorithmic complexity, vectorization, batching, async overlap, and bounded concurrency before coding, backed by the zero-dependency perf_run.py telemetry wrapper. Skip for trivial one-off scripts."
---

# Script & Workload Performance Engineering (`codebase-perf`)

Prevent conservative serial defaults and unmeasured optimization claims when writing or tuning compute-, batch-, I/O-, or GPU-heavy code across Claude Code, Codex, Antigravity, and DeepSeek Harness (`dsh`).

Read [references/anti-patterns.md](references/anti-patterns.md) for concrete CPU, I/O, PyTorch/GPU, and profiling recipes. For compute-heavy repositories that want standing benchmark gates, adapt `$DEVCRAFT_HOME/templates/codebase/benchmark-contract.md.tmpl`.

## Step 0 — Workload Activation Gate (Skip Trivial Work)

Apply this workflow **only** when the script or code path crosses at least one threshold:
- Processes bulk data or many files/records (batch transforms, ETL, scraping, dataset prep).
- Runs GPU training, inference, evaluation, or tensor/numeric kernels.
- Performs heavy disk/network I/O or is expected to run longer than `~15–30s`.
- Explicitly targets latency, throughput, or memory ceilings.

For trivial one-off helpers and small control scripts, write clean straightforward code without profiling boilerplate or speculative concurrency.

## Step 1 — Design-Before-Code Ladder

Before writing a heavy script, probe available local resources (`nproc`, `free -h`, `nvidia-smi` when present) without disturbing existing processes, identify the expected primary bottleneck, and walk this ladder **in order**:

1. **Algorithm & data layout first**: eliminate quadratic scans, repeated file/model reloads, unnecessary copies, and per-item serialization.
2. **Vectorization & batching**: replace Python per-item loops with vectorized libraries (`numpy`, `polars`, `pyarrow`) or batched GPU/API calls sized within verified memory headroom.
3. **Overlap I/O, preprocessing, and compute**: stream large datasets, prefetch asynchronously (`DataLoader(num_workers>0, pin_memory=True, persistent_workers=True)`, `non_blocking=True`), and remove hot-loop host-device syncs (`.item()`, `.cpu()`, per-step logging).
4. **Bounded concurrency (only after steps 1–3)**: bound workers to free cores/VRAM, leave OOM headroom, isolate output paths to prevent write races, and explicitly cap inner thread pools (`OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `torch.set_num_threads`) when spawning multiple processes to prevent nested-parallelism oversubscription.
5. **Simplicity exit**: if measurements show that a simpler or serial implementation is faster (e.g., process spawn or IPC overhead dominates), keep the simpler implementation.

## Step 2 — Measure With `perf_run.py`

Resolve the bundled zero-dependency telemetry wrapper via `DEVCRAFT_ROOT="${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}"`:

```sh
PERF_RUN="$DEVCRAFT_ROOT/skills/codebase/codebase-perf/scripts/perf_run.py"
python3 "$PERF_RUN" --label baseline --items 1000 -- <representative_command...>
```

Key guarantees of `perf_run.py`:
- Preserves child `stdout` verbatim (telemetry goes strictly to `stderr` or `--out-json <path>`) and returns the exact child exit code.
- Records monotonic wall-clock time, child-isolated CPU usage and peak RSS (via `os.wait4` on POSIX), optional throughput (`--items <N>`), and optional timeout-bounded `nvidia-smi` snapshots (`--gpu-mode auto|on|off`).
- Takes a pre-run GPU snapshot to detect competing host workloads (`gpu_contention_detected`) and separates VRAM delta from device totals.

## Step 3 — Metric Discipline & Profiling Loop

1. **Primary verdict**: correctness parity (same outputs within declared tolerance) + representative wall-clock/throughput (`items/s`, or `samples/s/GPU` / `tokens/s/GPU` with an explicit denominator) + peak RAM/VRAM within safe headroom.
2. **Metric escalation hierarchy (never trust `GPU-Util` alone)**: escalate diagnostics in order: `NVML GPU-Util` (coarse device-wide kernel-presence only—tiny kernels, competing jobs, or NCCL `AllReduce` spin-wait polling can report `85–95%+` while real throughput collapses) → `SM Active` (still includes stalled/waiting warps) → `Tensor Active` (tensor-pipe active cycles; optional) → **MFU** (`100 × F_effective_global / (elapsed_s × Σ dense_peak_FLOPs_per_s)` per PaLM §4.1 + Appendix B: count actual effective forward+backward work including attention/active-MoE FLOPs, exclude activation-recomputation FLOPs while keeping recomputation time in `elapsed_s`, and use SKU- and compute-dtype-matched **dense non-sparse** hardware peak summed across active GPUs). Never substitute `SM Active` or `Tensor Active` for MFU, and omit/return `None` whenever workload FLOPs or dense hardware peak cannot be verified.
3. **High GPU activity is diagnostic, not proof of compute efficiency**: reserve sustained `>= 95%` GPU activity targets strictly for attributable, steady-state compute-bound phases verified alongside throughput (note that `perf_run.py` reports device-wide `nvidia-smi` presence only, so silent/no-hint high `GPU-Util` paired with lagging throughput still requires profiling). Whenever throughput lags or activity stalls, profile before guessing (`cProfile` / `py-spy` for CPU; `torch.profiler` / `nsys` / hardware SM & Tensor counters for GPU timeline gaps) and report the actual bottleneck.
4. **Distributed GPU training telemetry (apply only to multi-rank GPU training)**:
   - **Cross-rank straggler visibility without hot-loop syncs**: never log `data_wait` only on rank 0 (which hides peer-rank stalls inside rank 0's `AllReduce`), and never insert unconditional per-step blocking `all_reduce` barriers into the hot loop (which amplify pipeline bubbles and risk collective deadlocks on uneven inputs, `DDP join()`, or divergent eval/checkpoint phases). Instead, record per-step host `data_wait` and optimizer-step `step_s` locally on data-loading ranks, batch element-wise `MAX` across the matching DP group at a shared, phase-guarded logging boundary (or reduce asynchronously / align offline), and keep straggler rank identity (`argmax`/timeline) because `MAX(data_wait)` and `MAX(step_s)` can originate from different ranks.
   - **Steady-state tail & logging discipline**: evaluate `step_s` (`mean`, `median`, `p95`, sample count `n`) over a fixed post-warmup steady-state window excluding warmup, eval, and checkpoint steps (bucketing variable sequence/frame lengths); treat `mean / median > 1.3` as a tail-stall investigation trigger rather than a standalone pass/fail gate. Log steady-state step timing, throughput per GPU, cross-rank max `data_wait`, and verified finite MFU on global rank 0 at a fixed post-warmup cadence, sourcing SKU dense peak TFLOPS from read-only runtime telemetry metadata/env/CLI without mutating frozen checkpoint/resume configs.
5. **No unmeasured speedup claims & clean A/B attribution**: compare before/after on identical representative workloads (fixing effective global batch, input distribution, hardware, and numerical parity; explicitly mark unmeasured design-only work as unverified). Change one optimization lever per iteration by default; whenever coupled levers (e.g., async checkpointing + prefetch) must land together, declare the joint attribution explicitly.
6. **Headroom check (anti-satisficing)**: after an initial measured speedup, compare against the workload's algorithmic, I/O, or hardware roofline ceiling to ask whether a higher-leverage structural shift (e.g., algorithmic rewrite, batching, or eliminating a serialization stage) remains. Cap default exploration at **at most one additional measured structural pass** unless explicit repository targets justify more; when opaque external I/O makes a credible ceiling unavailable, report uncertain headroom and stop, applying Step 1 item 5's simplicity exit whenever measurements favor simpler code.
