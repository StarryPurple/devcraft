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

1. **Primary verdict**: correctness parity (same outputs within declared tolerance) + representative wall-clock/throughput + peak RAM/VRAM within safe headroom.
2. **Treat `nvidia-smi` `GPU-Util` as diagnostic, never a standalone pass gate**: NVML `utilization.gpu` reports the percentage of a sample window during which *any* kernel ran device-wide—tiny inefficient kernels, memory stalls, or competing processes can report `95%+` while real throughput lags by an order of magnitude, whereas short smoke runs can miss sampling windows.
3. **When to target sustained `>= 95%` GPU activity**: reserve high sustained GPU utilization for attributable, steady-state GPU-compute-bound phases verified on representative workloads. If GPU activity remains low after batching, profile before guessing (`cProfile` / `py-spy` for CPU; `torch.profiler` / `nsys` for GPU timeline gaps) and report the actual bottleneck.
4. **No unmeasured speedup claims**: compare before/after on identical representative inputs (or explicitly mark unmeasured design-only work as unverified).
5. **Headroom check (anti-satisficing)**: after an initial measured speedup, compare against the workload's algorithmic, I/O, or hardware roofline ceiling to ask whether a higher-leverage structural shift (e.g., algorithmic rewrite, batching, or eliminating a serialization stage) remains. Cap default exploration at **at most one additional measured structural pass** unless explicit repository targets justify more; when opaque external I/O makes a credible ceiling unavailable, report uncertain headroom and stop, applying Step 1 item 5's simplicity exit whenever measurements favor simpler code.
