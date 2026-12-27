# Performance Anti-Patterns & Profiling Recipes (`codebase-perf`)

Quick reference for diagnosing and replacing conservative serial bottlenecks across CPU, I/O, GPU, and shell pipelines.

## Common Anti-Patterns & Direct Replacements

| Domain | Default Anti-Pattern | Higher-Leverage Replacement | Caveat / Guardrail |
| :--- | :--- | :--- | :--- |
| **Python / Tabular** | Row-wise `for` loops, `df.iterrows()`, repeated list appends | NumPy ufuncs, Polars/PyArrow columnar ops, preallocated arrays | Verify float precision and NaN/null parity |
| **CPU Parallelism** | Unbounded `multiprocessing.Pool()` alongside OpenMP/BLAS/PyTorch | Bounded `ProcessPoolExecutor(max_workers=W)` + `OMP_NUM_THREADS=1` / `MKL_NUM_THREADS=1` | Avoid oversubscription (`W * threads <= free_cores`); watch pickling overhead |
| **Disk / Dataset I/O** | Opening/parsing thousands of tiny JSON/image files serially | Shard into Parquet/WebDataset/LMDB/HDF5 or batch async prefetch; stream instead of loading whole file | Check disk IOPS vs. decompression CPU before adding threads |
| **Network / API Batching** | Sequential synchronous HTTP calls in a loop | `asyncio` + `httpx`/`aiohttp` with `asyncio.Semaphore(limit)` and backoff | Honor upstream rate limits and idempotency |
| **PyTorch Inference / Eval** | Batch size `1`, default grad tracking, FP32, `.item()` inside hot loop | Dynamic/padded batching, `torch.inference_mode()`, `torch.autocast("cuda", dtype=torch.bfloat16)`, move `.cpu()`/`.item()` outside step loop | Verify numerical tolerance under BF16/FP16; pad by length buckets to avoid wasted FLOPs |
| **PyTorch Data Loading** | `DataLoader(num_workers=0)` + synchronous `.to(device)` | `num_workers>0`, `pin_memory=True`, `persistent_workers=True`, `prefetch_factor>=2`, `tensor.to(device, non_blocking=True)` | Cap `num_workers` within RAM/shared-memory (`/dev/shm`) limits |
| **Multi-GPU Batch Scripts** | Single-GPU serial loop over independent shards/checkpoints | Probe free GPUs via `nvidia-smi`; launch one worker per free GPU with pinned `CUDA_VISIBLE_DEVICES=<id>` and disjoint output paths | Confirm GPU ownership before claiming shared cluster devices; leave VRAM headroom |
| **DDP / Multi-Rank Stragglers & NCCL Spin-Poll** | Logging `data_wait` only on rank 0, inserting per-step blocking `all_reduce`, or trusting `85–95%+` NVML `GPU-Util` | Record per-step `data_wait` and optimizer-step `step_s` locally on data-loading ranks; batch element-wise `MAX` across the DP group on a shared phase-guarded logging boundary (or offline); track straggler rank identity (`argmax`) and inspect steady-state `step_s` (`mean`/`median`/`p95`, `n`, flagging `mean/median > 1.3` for investigation) | Avoid collective mismatch/deadlock under `DDP join()` or divergent eval/checkpoint steps; check burst decode herds and cross-rank sequence/frame imbalance |
| **Synchronous Checkpoint Stalls** | Full synchronous rank-blocking checkpoint serialization inside the training step loop | Audit wall-clock gaps around checkpoint steps (investigate when gaps exceed `~1%` of steady-state wall time); offload to async CPU-staged snapshots when worthwhile | Require consistent state snapshots, host RAM headroom, bounded in-flight writes, error propagation, and recovery verification |
| **Unverified / Inflated MFU** | Treating `SM Active` or `Tensor Active` as MFU, dividing by 2:4 sparse marketing peak, dropping attention/active-MoE FLOPs, or mutating frozen checkpoint configs for peak overrides | Compute `100 × F_effective_global / (elapsed_s × Σ dense_peak_FLOPs_per_s)` (PaLM §4.1 + Appendix B: exclude recomputation FLOPs, keep recomputation time, match SKU + compute dtype dense peak via read-only runtime metadata/env/CLI) | Return `None` / omit MFU whenever workload FLOPs, mixed-precision baseline, or dense hardware peak cannot be verified |
| **Shell Pipelines** | `for f in *.log; do slow_cmd "$f"; done` | `xargs -0 -P <W>` or `parallel` with NUL delimiters and per-item atomic outputs | Never let parallel workers append concurrently to one unsynchronized output file |

## Minimal Profiling Recipes (Measure Before Rewriting)

### CPU Hotspots
```sh
# Python stdlib deterministic call profile (top 25 cumulative functions)
python3 -m cProfile -s cumulative script.py <args> | head -n 35

# Low-overhead sampling flamegraph (when py-spy is installed)
py-spy top -- python3 script.py <args>
```

### GPU Activity & Timeline Gaps
```sh
# Quick device-wide presence check (1s interval, 10 samples; note: NCCL spin-poll
# or tiny kernels can still read 85-100% here—escalate to SM/Tensor Active or profiler)
nvidia-smi dmon -s ucm -d 1 -c 10

# PyTorch profiler (identify CPU prep vs. H2D copy vs. collective wait vs. kernel gaps)
# Wrap 3-5 steady-state steps after warmup with torch.profiler.profile(...)
# and inspect prof.key_averages().table(sort_by="cuda_time_total", row_limit=20)

# NVIDIA Nsight Systems timeline (when nsys is installed)
nsys profile --stats=true -t cuda,nvtx,osrt -- python3 script.py <args>
```

## Resource Probe Before Heavy Execution

```sh
# Free CPUs, RAM, /dev/shm, and GPU memory/processes (read-only)
nproc && free -h && df -h /dev/shm
command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=index,name,utilization.gpu,memory.used,memory.total --format=csv,noheader
```
