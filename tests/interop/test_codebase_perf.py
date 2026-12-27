#!/usr/bin/env python3
"""Tests for codebase-perf perf_run.py telemetry wrapper and optional hook templates."""

from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PERF_RUN = (
    REPO_ROOT / "skills" / "codebase" / "codebase-perf" / "scripts" / "perf_run.py"
)
AGY_HOOK = (
    REPO_ROOT
    / "templates"
    / "collab"
    / "hooks"
    / "antigravity"
    / "devcraft-align-hook.py"
)
CODEX_HOOK_JSON = REPO_ROOT / "templates" / "collab" / "hooks" / "codex" / "hooks.json"
AGY_HOOK_JSON = (
    REPO_ROOT / "templates" / "collab" / "hooks" / "antigravity" / "hooks.json"
)


class TestCodebasePerf(unittest.TestCase):
    def test_perf_run_preserves_stdout_exit_code_and_writes_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_json = tmp_path / "telemetry.json"

            proc = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "off",
                    "--label",
                    "smoke",
                    "--items",
                    "250",
                    "--out-json",
                    str(out_json),
                    "--",
                    sys.executable,
                    "-c",
                    'import sys; sys.stdout.write("EXACT_STDOUT_LINE\\n")',
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(proc.stdout, "EXACT_STDOUT_LINE\n")
            self.assertIn("[perf-run:smoke]", proc.stderr)
            self.assertIn("gpu=off", proc.stderr)
            self.assertTrue(out_json.is_file())

            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], 1)
            self.assertEqual(data["label"], "smoke")
            self.assertEqual(data["exit_code"], 0)
            self.assertIsNone(data["signal"])
            self.assertGreaterEqual(data["wall_s"], 0.0)
            self.assertEqual(data["items"], 250.0)
            self.assertIsNotNone(data["rate_per_s"])
            self.assertEqual(data["gpu"]["mode"], "off")
            self.assertEqual(data["gpu"]["scope"], "device-wide")
            self.assertFalse(data["gpu"]["available"])
            if hasattr(os, "wait4"):
                self.assertIsNotNone(data["peak_rss_mib"])
                self.assertGreater(data["peak_rss_mib"], 0.0)

    def test_perf_run_rejects_target_and_ancestor_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            victim = tmp_path / "victim.txt"
            victim.write_text("KEEP_INTACT\n", encoding="utf-8")
            link = tmp_path / "out.json"
            link.symlink_to(victim)

            proc = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "off",
                    "--out-json",
                    str(link),
                    "--",
                    sys.executable,
                    "-c",
                    'print("OUT"); raise SystemExit(7)',
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 7)
            self.assertEqual(proc.stdout, "OUT\n")
            self.assertIn("refusing to overwrite symlinked", proc.stderr)
            self.assertEqual(victim.read_text(encoding="utf-8"), "KEEP_INTACT\n")

            # Ancestor directory symlink must also be rejected without creating nested files.
            real_dir = tmp_path / "real_dir"
            real_dir.mkdir()
            dir_link = tmp_path / "dir_link"
            dir_link.symlink_to(real_dir)
            escaped_out = dir_link / "nested" / "escaped.json"

            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "off",
                    "--out-json",
                    str(escaped_out),
                    "--",
                    sys.executable,
                    "-c",
                    "print('SAFE')",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc2.returncode, 0)
            self.assertEqual(proc2.stdout, "SAFE\n")
            self.assertIn("symlinked directory component", proc2.stderr)
            self.assertFalse((real_dir / "nested").exists())

    def test_perf_run_ignored_sigchld_closed_stderr_and_surrogate_argv(self) -> None:
        if os.name != "posix":
            return

        # 1. Inherited SIGCHLD=SIG_IGN must not turn exit 7 into exit 126.
        proc_chld = subprocess.run(
            [
                "sh",
                "-c",
                f"trap '' CHLD; exec '{sys.executable}' '{PERF_RUN}' --gpu-mode off -- sh -c 'exit 7'",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_chld.returncode, 7, msg=proc_chld.stderr)

        # 2. Closed stderr must never leak telemetry onto stdout.
        proc_closed = subprocess.run(
            [
                "sh",
                "-c",
                f"exec '{sys.executable}' '{PERF_RUN}' --gpu-mode off -- sh -c 'printf PURE_STDOUT; exit 7' 2>&-",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_closed.returncode, 7)
        self.assertEqual(proc_closed.stdout, "PURE_STDOUT")

        # 3. Non-UTF-8 argv bytes must not break --out-json or alter child exit code.
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "surrogate.json"
            proc_sur = subprocess.run(
                [
                    os.fsencode(sys.executable),
                    os.fsencode(str(PERF_RUN)),
                    b"--gpu-mode",
                    b"off",
                    b"--out-json",
                    os.fsencode(str(out_json)),
                    b"--",
                    os.fsencode(sys.executable),
                    b"-c",
                    b"raise SystemExit(7)",
                    b"raw\xffarg",
                ],
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_sur.returncode, 7)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["exit_code"], 7)

    def test_perf_run_forwards_sigterm_without_orphaning_child(self) -> None:
        if os.name != "posix":
            return
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "child.pid"
            wrapper = subprocess.Popen(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "off",
                    "--",
                    sys.executable,
                    "-c",
                    (
                        "import os, time; from pathlib import Path; "
                        f"Path({str(pid_file)!r}).write_text(str(os.getpid())); "
                        "time.sleep(30)"
                    ),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            deadline = time.monotonic() + 5.0
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(pid_file.exists(), msg="child did not start in time")
            child_pid = int(pid_file.read_text(encoding="utf-8").strip())

            wrapper.send_signal(signal.SIGTERM)
            rc = wrapper.wait(timeout=5.0)
            self.assertEqual(rc, 128 + signal.SIGTERM)
            # Confirm child PID is reaped / no longer alive.
            with self.assertRaises(ProcessLookupError):
                os.kill(child_pid, 0)

    def test_perf_run_mock_nvidia_smi_sampling_cuda_rules_and_zero_samples(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bin_dir = tmp_path / "bin"
            bin_dir.mkdir()
            state_file = tmp_path / "call_count.txt"
            out_json = tmp_path / "gpu_telemetry.json"

            # Call 1 is pre-run baseline (GPU 0 idle, GPU 1 busy/contended);
            # subsequent calls simulate high utilization & VRAM delta on GPU 0.
            mock_smi = bin_dir / "nvidia-smi"
            mock_smi.write_text(
                f"#!{sys.executable}\n"
                "from pathlib import Path\n"
                f"sf = Path({str(state_file)!r})\n"
                "n = int(sf.read_text()) + 1 if sf.exists() else 1\n"
                "sf.write_text(str(n))\n"
                "if n == 1:\n"
                "    print('0, GPU-0000abcd, 2, 100, 24576')\n"
                "    print('1, GPU-1111ef00, 92, 4096, 24576')\n"
                "else:\n"
                "    print('0, GPU-0000abcd, 96, 6100, 24576')\n"
                "    print('1, GPU-1111ef00, 50, 4096, 24576')\n",
                encoding="utf-8",
            )
            mock_smi.chmod(0o755)

            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

            # 1. `0,-1,1` stops at `-1`, exposing only GPU 0.
            env["CUDA_VISIBLE_DEVICES"] = "0,-1,1"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "auto",
                    "--sample-ms",
                    "100",
                    "--out-json",
                    str(out_json),
                    "--",
                    sys.executable,
                    "-c",
                    'import time; time.sleep(0.25); print("GPU_OK")',
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(proc.stdout, "GPU_OK\n")

            data = json.loads(out_json.read_text(encoding="utf-8"))
            gpu = data["gpu"]
            self.assertTrue(gpu["available"])
            self.assertTrue(gpu["runtime_sampled"])
            self.assertEqual(gpu["scope"], "device-wide")
            self.assertFalse(gpu["contention_detected"])
            self.assertEqual(len(gpu["devices"]), 1)
            dev0 = gpu["devices"][0]
            self.assertEqual(dev0["index"], 0)
            self.assertGreaterEqual(dev0["util_max_pct"], 90.0)
            self.assertAlmostEqual(dev0["vram_delta_mib"], 6000.0, delta=1.0)

            # 2. `-1` hides all GPUs.
            state_file.unlink()
            env["CUDA_VISIBLE_DEVICES"] = "-1"
            out_hidden = tmp_path / "gpu_hidden.json"
            proc_hidden = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "auto",
                    "--out-json",
                    str(out_hidden),
                    "--",
                    sys.executable,
                    "-c",
                    "pass",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_hidden.returncode, 0)
            self.assertFalse(
                json.loads(out_hidden.read_text(encoding="utf-8"))["gpu"]["available"]
            )

            # 3. Lowercase UUID prefix + zero runtime samples must NOT fabricate 92% runtime util.
            state_file.unlink()
            env["CUDA_VISIBLE_DEVICES"] = "gpu-1111"
            out_fast = tmp_path / "gpu_zero_sample.json"
            proc_fast = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "auto",
                    "--sample-ms",
                    "5000",
                    "--out-json",
                    str(out_fast),
                    "--",
                    sys.executable,
                    "-c",
                    "pass",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_fast.returncode, 0, msg=proc_fast.stderr)
            data_fast = json.loads(out_fast.read_text(encoding="utf-8"))
            self.assertTrue(data_fast["gpu"]["contention_detected"])
            self.assertEqual(len(data_fast["gpu"]["devices"]), 1)
            dev1 = data_fast["gpu"]["devices"][0]
            self.assertEqual(dev1["index"], 1)
            if not dev1["runtime_sampled"]:
                self.assertIsNone(dev1["util_p50_pct"])
                self.assertEqual(dev1["util_baseline_pct"], 92.0)
                self.assertIn("no-runtime-sample", proc_fast.stderr)

    def test_perf_run_gracefully_handles_missing_nvidia_smi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "no_gpu.json"
            env = dict(os.environ)
            env["PATH"] = ""

            proc = subprocess.run(
                [
                    sys.executable,
                    str(PERF_RUN),
                    "--gpu-mode",
                    "on",
                    "--out-json",
                    str(out_json),
                    "--",
                    sys.executable,
                    "-c",
                    'print("CPU_ONLY")',
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(proc.stdout, "CPU_ONLY\n")
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertFalse(data["gpu"]["available"])
            self.assertIn("gpu=unavailable", proc.stderr)
            self.assertIn("--gpu-mode=on requested", proc.stderr)

    def test_hook_templates_execute_safely_and_enforce_antigravity_contract(
        self,
    ) -> None:
        # 1. Codex SessionStart command must emit valid JSON and resist CWD python module hijacking.
        codex_cfg = json.loads(CODEX_HOOK_JSON.read_text(encoding="utf-8"))
        codex_cmd = codex_cfg["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as untrusted_cwd:
            (Path(untrusted_cwd) / "json.py").write_text(
                'raise RuntimeError("HIJACKED_FROM_CWD")\n', encoding="utf-8"
            )
            c_proc = subprocess.run(
                ["sh", "-c", codex_cmd],
                cwd=untrusted_cwd,
                capture_output=True,
                text=True,
                check=True,
            )
            parsed = json.loads(c_proc.stdout)
            self.assertEqual(
                parsed["hookSpecificOutput"]["hookEventName"], "SessionStart"
            )
            self.assertIn(
                "codebase-perf", parsed["hookSpecificOutput"]["additionalContext"]
            )

        # 2. Antigravity hooks.json command executes cleanly from hooks.json's own directory.
        agy_cfg = json.loads(AGY_HOOK_JSON.read_text(encoding="utf-8"))
        agy_cmd = agy_cfg["devcraft-align-reanchor"]["PreInvocation"][0]["command"]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            artifact_dir = tmp_path / "artifacts"
            transcript = tmp_path / "transcript.jsonl"
            transcript.write_text(
                '{"type": "USER", "step_index": 1}\n', encoding="utf-8"
            )

            def invoke_via_hooks_json(
                payload: dict[str, object], *, perf_override: str | None = None
            ) -> dict[str, object]:
                env = dict(os.environ)
                cmd = agy_cmd
                if perf_override is not None:
                    cmd = f"DEVCRAFT_ALIGN_PERF={perf_override} {sys.executable} ./devcraft-align-hook.py"
                proc = subprocess.run(
                    ["sh", "-c", cmd],
                    cwd=AGY_HOOK_JSON.parent,
                    input=json.dumps(payload),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return json.loads(proc.stdout)

            base_payload = {
                "conversationId": "conv-perf-test",
                "artifactDirectoryPath": str(artifact_dir),
                "transcriptPath": str(transcript),
                "invocationNum": 0,
                "lastUserInput": "Write a training script",
            }

            # Relay envelope is ignored without initializing state.
            self.assertEqual(
                invoke_via_hooks_json(
                    {
                        **base_payload,
                        "lastUserInput": "[DEVCRAFT-RELAY-ENVELOPE]\nRole: BOUNDED_WORKER",
                    }
                ),
                {},
            )

            # Non-first invocation within a turn returns {}.
            self.assertEqual(
                invoke_via_hooks_json({**base_payload, "invocationNum": 1}), {}
            )

            # First normal turn via hooks.json injects startup anchor with perf_run.py.
            first = invoke_via_hooks_json(base_payload)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("codebase-perf", msg)
            self.assertIn("perf_run.py", msg)

            # Subsequent normal turn is debounced to {}.
            self.assertEqual(invoke_via_hooks_json(base_payload), {})

            # Completed SYSTEM CHECKPOINT triggers compact re-anchor once (even if step_index omitted).
            transcript.write_text(
                transcript.read_text(encoding="utf-8")
                + json.dumps(
                    {
                        "type": "CHECKPOINT",
                        "source": "SYSTEM",
                        "status": "DONE",
                        "step_index": 42,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            compacted = invoke_via_hooks_json(base_payload, perf_override="0")
            c_msg = compacted["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("compact re-anchor", c_msg)
            self.assertNotIn("perf_run.py", c_msg)

            # Later checkpoint without step_index still triggers because marker uses line number.
            transcript.write_text(
                transcript.read_text(encoding="utf-8")
                + json.dumps(
                    {
                        "type": "CHECKPOINT",
                        "source": "SYSTEM",
                        "status": "DONE",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            compacted2 = invoke_via_hooks_json(base_payload, perf_override="1")
            self.assertIn(
                "perf_run.py",
                compacted2["injectSteps"][0]["systemMessage"]["systemMessage"],
            )

            # Unwritable artifact AND unwritable fallback state subdir fail quiet `{}` instead of repeating.
            if os.name == "posix" and os.geteuid() != 0:
                ro_root = tmp_path / "ro_state"
                ro_root.mkdir()
                ro_tmp = tmp_path / "ro_tmp"
                uid = os.getuid()
                ro_hook_dir = ro_tmp / f"devcraft-align-hook-{uid}"
                ro_hook_dir.mkdir(parents=True)
                ro_root.chmod(0o555)
                ro_hook_dir.chmod(0o555)
                try:
                    ro_env = dict(os.environ)
                    ro_env["TMPDIR"] = str(ro_tmp)
                    ro_payload = {
                        **base_payload,
                        "conversationId": "conv-unwritable",
                        "artifactDirectoryPath": str(ro_root / "nope_art"),
                    }
                    ro_proc = subprocess.run(
                        [sys.executable, str(AGY_HOOK)],
                        input=json.dumps(ro_payload),
                        env=ro_env,
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    self.assertEqual(json.loads(ro_proc.stdout), {})
                finally:
                    ro_hook_dir.chmod(0o755)
                    ro_root.chmod(0o755)

    def test_perf_run_executable_bit(self) -> None:
        if os.name == "posix":
            mode = stat.S_IMODE(PERF_RUN.stat().st_mode)
            self.assertTrue(
                bool(mode & stat.S_IXUSR), msg="perf_run.py should be executable"
            )


if __name__ == "__main__":
    unittest.main()
