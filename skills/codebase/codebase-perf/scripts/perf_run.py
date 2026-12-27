#!/usr/bin/env python3
"""Zero-dependency execution telemetry wrapper for devcraft `codebase-perf`.

Runs a target command while preserving its stdout and exit code verbatim,
emitting compact wall-clock, child CPU, peak RSS, and optional device-wide
NVIDIA GPU telemetry strictly to stderr and/or `--out-json`.
"""

from __future__ import annotations

import argparse
import errno
import json
import math
import os
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NVIDIA_QUERY_FIELDS = "index,uuid,utilization.gpu,memory.used,memory.total"
GPU_QUERY_TIMEOUT_S = 2.0


@dataclass(frozen=True)
class GpuSnapshot:
    index: int
    uuid: str
    util_pct: float
    vram_used_mib: float
    vram_total_mib: float


def _sanitize_text(text: str) -> str:
    """Replace lone surrogates (e.g. non-UTF-8 argv bytes) so UTF-8 JSON never fails."""
    if not any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        return text
    return text.encode("utf-8", errors="surrogateescape").decode(
        "utf-8", errors="replace"
    )


def _stderr_writable() -> bool:
    if sys.stderr is None or getattr(sys.stderr, "closed", False):
        return False
    try:
        fd = sys.stderr.fileno()
    except (AttributeError, OSError, ValueError):
        return True
    try:
        os.fstat(fd)
        return True
    except OSError:
        return False


def _safe_stderr_write(message: str) -> None:
    if not _stderr_writable():
        return
    try:
        sys.stderr.write(f"{message}\n")
        sys.stderr.flush()
    except OSError:
        pass


def _parse_float(raw: str) -> float | None:
    text = raw.strip()
    if not text or text.upper() in {"N/A", "[N/A]", "[NOT SUPPORTED]"}:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def _parse_visible_gpu_tokens(env_val: str | None) -> list[int | str] | None:
    """Parse CUDA_VISIBLE_DEVICES left-to-right following NVIDIA visibility rules.

    Returns None when unfiltered, or an ordered list of non-negative device
    indices and lowercase UUID prefixes up to (and excluding) the first invalid
    token (e.g. `-1` stops parsing; `0,-1,1` exposes only device `0`).
    """
    if env_val is None:
        return None
    stripped = env_val.strip()
    if not stripped or stripped.lower() in {"none", "nodevfiles"}:
        return []
    tokens: list[int | str] = []
    for raw_tok in stripped.split(","):
        tok = raw_tok.strip()
        if not tok:
            break
        if tok.isdigit():
            tokens.append(int(tok))
            continue
        low = tok.lower()
        if low.startswith(("gpu-", "mig-")):
            tokens.append(low)
            continue
        # Negative integer (e.g. -1) or invalid specifier halts CUDA parsing.
        break
    return tokens


def _filter_snapshots_by_cuda_visible(
    snapshots: list[GpuSnapshot],
    visible_tokens: list[int | str] | None,
) -> list[GpuSnapshot]:
    if visible_tokens is None:
        return snapshots
    if not visible_tokens:
        return []

    by_idx = {snap.index: snap for snap in snapshots}
    selected: list[GpuSnapshot] = []
    seen_indices: set[int] = set()
    for tok in visible_tokens:
        if isinstance(tok, int):
            snap = by_idx.get(tok)
            if snap is None:
                # Out-of-range numeric index halts CUDA device enumeration.
                break
            if snap.index not in seen_indices:
                seen_indices.add(snap.index)
                selected.append(snap)
        else:
            matches = [s for s in snapshots if s.uuid.lower().startswith(tok)]
            if len(matches) != 1:
                # Ambiguous or unknown UUID prefix stops CUDA enumeration.
                break
            snap = matches[0]
            if snap.index not in seen_indices:
                seen_indices.add(snap.index)
                selected.append(snap)
    return selected


def query_nvidia_smi(
    nvidia_smi_bin: str,
    visible_tokens: list[int | str] | None = None,
) -> list[GpuSnapshot] | None:
    """Query device-wide GPU utilization/VRAM once with a strict timeout."""
    try:
        proc = subprocess.run(
            [
                nvidia_smi_bin,
                f"--query-gpu={NVIDIA_QUERY_FIELDS}",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=GPU_QUERY_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None

    snapshots: list[GpuSnapshot] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        try:
            idx = int(parts[0])
        except ValueError:
            continue
        uuid = parts[1]
        util = _parse_float(parts[2])
        used = _parse_float(parts[3])
        total = _parse_float(parts[4])
        if util is None or used is None or total is None:
            continue
        snapshots.append(
            GpuSnapshot(
                index=idx,
                uuid=uuid,
                util_pct=util,
                vram_used_mib=used,
                vram_total_mib=total,
            )
        )
    return _filter_snapshots_by_cuda_visible(snapshots, visible_tokens)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return ordered[low]
    frac = rank - low
    return ordered[low] + frac * (ordered[high] - ordered[low])


def _aggregate_gpu_samples(
    baseline: list[GpuSnapshot] | None,
    series: list[list[GpuSnapshot]],
) -> dict[str, Any]:
    baseline_map: dict[int, GpuSnapshot] = {
        snap.index: snap for snap in (baseline or [])
    }
    by_idx: dict[int, list[GpuSnapshot]] = {}
    for batch in series:
        for snap in batch:
            by_idx.setdefault(snap.index, []).append(snap)

    all_indices = sorted(set(baseline_map) | set(by_idx))
    devices: list[dict[str, Any]] = []
    contention = False
    for idx in all_indices:
        snaps = by_idx.get(idx, [])
        base = baseline_map.get(idx)
        base_util = base.util_pct if base is not None else None
        base_vram = base.vram_used_mib if base is not None else None
        if base is not None and (base.util_pct >= 10.0 or base.vram_used_mib >= 1024.0):
            contention = True

        if snaps:
            utils = [s.util_pct for s in snaps]
            vrams = [s.vram_used_mib for s in snaps]
            total_mib = snaps[-1].vram_total_mib
            vram_peak = max(vrams)
            vram_delta = (
                round(max(0.0, vram_peak - base.vram_used_mib), 1)
                if base is not None
                else None
            )
            devices.append(
                {
                    "index": idx,
                    "samples": len(snaps),
                    "runtime_sampled": True,
                    "util_baseline_pct": round(base_util, 1)
                    if base_util is not None
                    else None,
                    "util_p50_pct": round(_percentile(utils, 50.0), 1),
                    "util_p95_pct": round(_percentile(utils, 95.0), 1),
                    "util_max_pct": round(max(utils), 1),
                    "vram_baseline_mib": round(base_vram, 1)
                    if base_vram is not None
                    else None,
                    "vram_peak_mib": round(vram_peak, 1),
                    "vram_delta_mib": vram_delta,
                    "vram_total_mib": round(total_mib, 1),
                }
            )
        elif base is not None:
            # Zero runtime samples captured; never fabricate runtime util from pre-run baseline.
            devices.append(
                {
                    "index": idx,
                    "samples": 0,
                    "runtime_sampled": False,
                    "util_baseline_pct": round(base.util_pct, 1),
                    "util_p50_pct": None,
                    "util_p95_pct": None,
                    "util_max_pct": None,
                    "vram_baseline_mib": round(base.vram_used_mib, 1),
                    "vram_peak_mib": None,
                    "vram_delta_mib": None,
                    "vram_total_mib": round(base.vram_total_mib, 1),
                }
            )

    return {
        "scope": "device-wide",
        "available": bool(devices),
        "runtime_sampled": bool(series),
        "sample_batches": len(series),
        "contention_detected": contention,
        "devices": devices,
    }


def _ru_maxrss_to_mib(ru_maxrss: int) -> float:
    if sys.platform == "darwin":
        return ru_maxrss / (1024.0 * 1024.0)
    return ru_maxrss / 1024.0


def _build_hints(record: dict[str, Any]) -> list[str]:
    hints: list[str] = []
    wall_s = float(record["wall_s"])
    cpu_cores = int(record.get("cpu_cores") or 1)
    cpu_pct = record.get("child_cpu_pct")
    gpu = record.get("gpu") or {}
    devices = gpu.get("devices") or []

    if gpu.get("contention_detected"):
        hints.append(
            "gpu-contention-detected: pre-run GPU activity/VRAM was non-trivial; device-wide util may include other processes"
        )

    sampled_devices = [d for d in devices if d.get("runtime_sampled")]
    gpu_touched = any(
        (d.get("vram_delta_mib") or 0.0) >= 64.0
        or (d.get("util_max_pct") or 0.0) >= 5.0
        for d in sampled_devices
    )
    max_gpu_p50 = max(
        (
            float(d["util_p50_pct"])
            for d in sampled_devices
            if d["util_p50_pct"] is not None
        ),
        default=0.0,
    )

    if (
        wall_s >= 15.0
        and cpu_cores >= 4
        and isinstance(cpu_pct, (int, float))
        and cpu_pct < 120.0
        and not (gpu_touched and max_gpu_p50 >= 50.0)
    ):
        hints.append(
            "low-cpu-parallelism: wall>=15s with <=1.2 core average; check vectorization, async I/O, or bounded multiprocessing (cap OMP_NUM_THREADS)"
        )

    if (
        gpu.get("available")
        and gpu.get("sample_batches", 0) >= 3
        and wall_s >= 5.0
        and gpu_touched
        and max_gpu_p50 < 70.0
    ):
        hints.append(
            "gpu-underutilized: device-wide util p50<70% on touched GPU; check batch size, DataLoader workers/pin_memory, host-device sync (.item/.cpu), or profile with torch.profiler/nsys"
        )

    return hints


def _format_summary_line(record: dict[str, Any]) -> str:
    parts: list[str] = []
    label = record.get("label")
    prefix = f"[perf-run:{label}]" if label else "[perf-run]"
    parts.append(f"exit={record['exit_code']}")
    parts.append(f"wall={record['wall_s']:.3f}s")
    if record.get("child_cpu_pct") is not None:
        parts.append(f"cpu={record['child_cpu_pct']:.1f}%/{record['cpu_cores']}c")
    else:
        parts.append("cpu=unavailable")
    if record.get("peak_rss_mib") is not None:
        parts.append(f"peak_rss={record['peak_rss_mib']:.1f}MiB")
    else:
        parts.append("peak_rss=unavailable")
    if record.get("rate_per_s") is not None:
        parts.append(f"rate={record['rate_per_s']:.2f}/s")

    gpu = record.get("gpu") or {}
    if gpu.get("mode") == "off":
        parts.append("gpu=off")
    elif not gpu.get("available"):
        parts.append("gpu=unavailable")
    else:
        dev_chunks: list[str] = []
        for dev in gpu.get("devices") or []:
            if dev.get("runtime_sampled"):
                dev_chunks.append(
                    f"gpu{dev['index']}(device-wide p50/p95={dev['util_p50_pct']:.0f}%/{dev['util_p95_pct']:.0f}%,"
                    f"vram_peak={dev['vram_peak_mib']:.0f}/{dev['vram_total_mib']:.0f}MiB)"
                )
            else:
                dev_chunks.append(
                    f"gpu{dev['index']}(no-runtime-sample,vram_base={dev['vram_baseline_mib']:.0f}/{dev['vram_total_mib']:.0f}MiB)"
                )
        if dev_chunks:
            parts.append(" ".join(dev_chunks))
        if gpu.get("contention_detected"):
            parts.append("gpu_contention=true")

    line = f"{prefix} " + " | ".join(parts)
    hints = record.get("hints") or []
    if hints:
        hint_lines = "\n".join(f"{prefix} hint: {h}" for h in hints)
        return f"{line}\n{hint_lines}"
    return line


def _open_nofollow_dir(parent: Path) -> int:
    """Open/create `parent` step-by-step from root rejecting symlinks at every step."""
    abs_parent = Path(os.path.abspath(str(parent)))
    o_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    cur_fd = os.open(
        abs_parent.anchor or "/", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    )
    try:
        for part in abs_parent.parts[1:]:
            try:
                next_fd = os.open(part, o_flags, dir_fd=cur_fd)
            except FileNotFoundError:
                os.mkdir(part, 0o755, dir_fd=cur_fd)
                next_fd = os.open(part, o_flags, dir_fd=cur_fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise OSError(
                        f"refusing to traverse symlinked directory component: {part}"
                    ) from exc
                raise
            os.close(cur_fd)
            cur_fd = next_fd
        return cur_fd
    except Exception:
        os.close(cur_fd)
        raise


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    if not path.name or path.name in (".", ".."):
        raise OSError(f"invalid output file path: {path}")
    serialized = json.dumps(payload, indent=2, ensure_ascii=True) + "\n"
    encoded = serialized.encode("utf-8")

    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        if path.is_symlink():
            raise OSError(f"refusing to overwrite symlinked output file: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encoded)
        return

    dir_fd = _open_nofollow_dir(path.parent)
    tmp_name: str | None = None
    try:
        try:
            st = os.lstat(path.name, dir_fd=dir_fd)
            if stat.S_ISLNK(st.st_mode):
                raise OSError(f"refusing to overwrite symlinked output file: {path}")
            if not stat.S_ISREG(st.st_mode):
                raise OSError(f"refusing to overwrite non-regular output file: {path}")
        except FileNotFoundError:
            pass

        pid = os.getpid()
        for attempt in range(32):
            candidate = f".perf_run.{pid}.{time.monotonic_ns()}.{attempt}.tmp"
            try:
                tmp_fd = os.open(
                    candidate,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                    dir_fd=dir_fd,
                )
                tmp_name = candidate
                break
            except FileExistsError:
                continue
        else:
            raise OSError(f"failed creating temporary file in {path.parent}")

        try:
            with os.fdopen(tmp_fd, "wb") as fh:
                fh.write(encoded)
                fh.flush()
            # Re-verify target before dirfd-pinned rename.
            try:
                st_final = os.lstat(path.name, dir_fd=dir_fd)
                if stat.S_ISLNK(st_final.st_mode):
                    raise OSError(
                        f"refusing to overwrite symlinked output file: {path}"
                    )
            except FileNotFoundError:
                pass
            os.replace(tmp_name, path.name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            tmp_name = None
        finally:
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass
    finally:
        os.close(dir_fd)


def _terminate_and_reap(proc: subprocess.Popen[Any], sig: int) -> int:
    """Forward a signal to child, escalating to SIGKILL if it refuses to exit."""
    try:
        proc.send_signal(sig)
    except OSError:
        pass
    try:
        return int(proc.wait(timeout=3.0))
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        return int(proc.wait())


def _run_command(
    cmd: list[str],
    *,
    gpu_mode: str,
    sample_ms: int,
    items: float | None,
    label: str | None,
) -> dict[str, Any]:
    nvidia_smi_bin = shutil.which("nvidia-smi") if gpu_mode != "off" else None
    visible_tokens = _parse_visible_gpu_tokens(os.environ.get("CUDA_VISIBLE_DEVICES"))

    gpu_baseline: list[GpuSnapshot] | None = None
    if nvidia_smi_bin is not None:
        gpu_baseline = query_nvidia_smi(nvidia_smi_bin, visible_tokens)

    gpu_series: list[list[GpuSnapshot]] = []
    stop_event = threading.Event()
    sampler_thread: threading.Thread | None = None

    def _sampler_loop() -> None:
        assert nvidia_smi_bin is not None
        interval_s = sample_ms / 1000.0
        if not stop_event.wait(min(0.05, interval_s)):
            snap = query_nvidia_smi(nvidia_smi_bin, visible_tokens)
            if snap:
                gpu_series.append(snap)
        while not stop_event.wait(interval_s):
            snap = query_nvidia_smi(nvidia_smi_bin, visible_tokens)
            if snap:
                gpu_series.append(snap)

    # Restore SIGCHLD to default so inherited SIG_IGN never breaks os.wait4 (ECHILD).
    prev_sigchld: Any = None
    if hasattr(signal, "SIGCHLD"):
        prev_sigchld = signal.getsignal(signal.SIGCHLD)
        if prev_sigchld == signal.SIG_IGN:
            signal.signal(signal.SIGCHLD, signal.SIG_DFL)

    proc: subprocess.Popen[Any] | None = None
    received_signal: list[int] = []
    prev_sigterm: Any = None
    prev_sigint: Any = None
    child_user_s: float | None = None
    child_sys_s: float | None = None
    peak_rss_mib: float | None = None
    raw_rc: int | None = None

    def _forward_signal(signum: int, _frame: Any) -> None:
        received_signal.append(signum)
        if proc is not None and proc.poll() is None:
            try:
                proc.send_signal(signum)
            except OSError:
                pass

    start_ns = time.monotonic_ns()
    try:
        if hasattr(signal, "SIGTERM"):
            prev_sigterm = signal.signal(signal.SIGTERM, _forward_signal)
        if hasattr(signal, "SIGINT"):
            prev_sigint = signal.signal(signal.SIGINT, _forward_signal)

        proc = subprocess.Popen(cmd)
        if nvidia_smi_bin is not None and gpu_baseline is not None:
            sampler_thread = threading.Thread(target=_sampler_loop, daemon=True)
            sampler_thread.start()

        if hasattr(os, "wait4"):
            while True:
                try:
                    _, wait_status, rusage = os.wait4(proc.pid, 0)
                    raw_rc = os.waitstatus_to_exitcode(wait_status)
                    proc.returncode = raw_rc
                    child_user_s = float(rusage.ru_utime)
                    child_sys_s = float(rusage.ru_stime)
                    peak_rss_mib = round(_ru_maxrss_to_mib(int(rusage.ru_maxrss)), 2)
                    break
                except InterruptedError:
                    if received_signal and proc.poll() is None:
                        raw_rc = _terminate_and_reap(proc, received_signal[-1])
                        break
                    continue
        else:
            raw_rc = int(proc.wait())
    except BaseException:
        if proc is not None and proc.poll() is None:
            sig = received_signal[-1] if received_signal else signal.SIGTERM
            _terminate_and_reap(proc, sig)
        raise
    finally:
        end_ns = time.monotonic_ns()
        stop_event.set()
        if sampler_thread is not None:
            sampler_thread.join(timeout=GPU_QUERY_TIMEOUT_S + 0.5)
        if prev_sigterm is not None:
            signal.signal(signal.SIGTERM, prev_sigterm)
        if prev_sigint is not None:
            signal.signal(signal.SIGINT, prev_sigint)
        if prev_sigchld == signal.SIG_IGN and hasattr(signal, "SIGCHLD"):
            signal.signal(signal.SIGCHLD, prev_sigchld)

    assert raw_rc is not None
    terminated_signal = -raw_rc if raw_rc < 0 else None
    exit_code = 128 + terminated_signal if terminated_signal is not None else raw_rc

    wall_s = max(0.0, (end_ns - start_ns) / 1e9)
    cpu_cores = os.cpu_count() or 1
    child_cpu_pct: float | None = None
    if child_user_s is not None and child_sys_s is not None and wall_s > 0.0:
        child_cpu_pct = round(((child_user_s + child_sys_s) / wall_s) * 100.0, 1)

    rate_per_s: float | None = None
    if items is not None and wall_s > 0.0:
        rate_per_s = round(items / wall_s, 3)

    if gpu_mode == "off":
        gpu_summary: dict[str, Any] = {
            "mode": "off",
            "scope": "device-wide",
            "available": False,
            "runtime_sampled": False,
            "sample_batches": 0,
            "contention_detected": False,
            "devices": [],
        }
    elif nvidia_smi_bin is None or gpu_baseline is None:
        gpu_summary = {
            "mode": gpu_mode,
            "scope": "device-wide",
            "available": False,
            "runtime_sampled": False,
            "sample_batches": 0,
            "contention_detected": False,
            "devices": [],
        }
    else:
        gpu_summary = _aggregate_gpu_samples(gpu_baseline, gpu_series)
        gpu_summary["mode"] = gpu_mode

    record: dict[str, Any] = {
        "schema_version": 1,
        "label": _sanitize_text(label) if label is not None else None,
        "command": [_sanitize_text(tok) for tok in cmd],
        "exit_code": exit_code,
        "signal": terminated_signal,
        "wall_s": round(wall_s, 4),
        "cpu_cores": cpu_cores,
        "child_user_s": round(child_user_s, 4) if child_user_s is not None else None,
        "child_sys_s": round(child_sys_s, 4) if child_sys_s is not None else None,
        "child_cpu_pct": child_cpu_pct,
        "peak_rss_mib": peak_rss_mib,
        "items": items,
        "rate_per_s": rate_per_s,
        "gpu": gpu_summary,
    }
    record["hints"] = _build_hints(record)
    return record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perf_run.py",
        description=(
            "Measure wall-clock, child CPU, peak RSS, and optional device-wide GPU telemetry "
            "without altering child stdout or exit code."
        ),
    )
    parser.add_argument(
        "--gpu-mode",
        choices=("auto", "on", "off"),
        default="auto",
        help="GPU sampling via nvidia-smi: auto (sample if present), on (always warn if unavailable, fail-open), off (skip)",
    )
    parser.add_argument(
        "--sample-ms",
        type=int,
        default=500,
        help="GPU sampling interval in milliseconds (100..10000, default: 500)",
    )
    parser.add_argument(
        "--items",
        type=float,
        default=None,
        help="Optional workload item count (>0) for computing rate_per_s",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="Optional short run label (e.g., baseline, optimized)",
    )
    parser.add_argument(
        "--out-json",
        default=None,
        help="Optional file path to write structured JSON telemetry atomically (warning-only on I/O failure)",
    )
    parser.add_argument(
        "--quiet-stderr",
        action="store_true",
        help="Suppress the stderr summary line (useful with --out-json)",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Target command to run (prefix with `--` to separate flags)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error(
            "a target command is required (e.g., `perf_run.py -- python3 train.py`)"
        )
    if not (100 <= args.sample_ms <= 10000):
        parser.error("--sample-ms must be between 100 and 10000")
    if args.items is not None and (not math.isfinite(args.items) or args.items <= 0.0):
        parser.error("--items must be a finite positive number")

    try:
        record = _run_command(
            cmd,
            gpu_mode=args.gpu_mode,
            sample_ms=args.sample_ms,
            items=args.items,
            label=args.label,
        )
    except FileNotFoundError as exc:
        _safe_stderr_write(
            f"[perf-run] command not found: {_sanitize_text(cmd[0])} ({exc})"
        )
        return 127
    except OSError as exc:
        _safe_stderr_write(
            f"[perf-run] failed to launch {_sanitize_text(cmd[0])}: {exc}"
        )
        return 126

    if args.gpu_mode == "on" and not record["gpu"]["available"]:
        _safe_stderr_write(
            "[perf-run] warning: --gpu-mode=on requested but nvidia-smi GPU telemetry was unavailable"
        )

    if args.out_json:
        try:
            _write_json_atomic(Path(args.out_json), record)
        except (OSError, ValueError, TypeError) as exc:
            _safe_stderr_write(f"[perf-run] warning: failed writing --out-json: {exc}")

    if not args.quiet_stderr:
        _safe_stderr_write(_format_summary_line(record))

    return int(record["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
