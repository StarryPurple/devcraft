"""Unit and live-sandbox tests for `skills/collab/relay-review/scripts/review_sandbox.py`."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_SCRIPT = (
    REPO_ROOT / "skills" / "collab" / "relay-review" / "scripts" / "review_sandbox.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("review_sandbox", SANDBOX_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bwrap_available() -> bool:
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False
    proc = subprocess.run(
        [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "/bin/true"],
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0


def _init_git_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(
        ["git", "-C", str(path), "config", "user.email", "t@example.com"], check=True
    )
    subprocess.run(
        ["git", "-C", str(path), "config", "user.name", "Tester"], check=True
    )
    (path / "mod.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "mod.py"], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", "init"], check=True)


def _write_worker_toml(path: Path, *, read_and_test: str = "auto") -> None:
    path.write_text(
        "schema_version = 1\n"
        'status = "configured"\n\n'
        "[human]\n"
        'language = "en"\n'
        'code_terms = "en-literal"\n'
        'verbosity = "concise"\n'
        'pushback_style = "direct"\n\n'
        "[human.autonomy]\n"
        f'read_and_test = "{read_and_test}"\n'
        'code_edits = "auto"\n'
        'destructive_or_git = "confirm"\n\n'
        "[runners.codex_rev]\n"
        'command = "env"\n'
        'model_family = "openai"\n'
        'read_only_args = ["http_proxy=http://127.0.0.1:7890", "codex", "exec", "--ephemeral", "-s", "read-only", "-m", "gpt-6.3-astra", "-c", "model_reasoning_effort=\\"high\\""]\n'
        'counter_bias = ""\n\n'
        "[runners.dsh_rev]\n"
        'command = "env"\n'
        'model_family = "deepseek"\n'
        'read_only_args = ["DSH_PERMISSION_MODE=read-only", "dsh", "--profile", "headless"]\n'
        'counter_bias = ""\n\n'
        "[roles]\n"
        'preferred_reviewers = ["codex_rev", "dsh_rev"]\n'
        'preferred_council = ["dsh_rev", "codex_rev"]\n'
        'preferred_workers = ["codex_rev"]\n'
        "max_parallel_workers = 2\n",
        encoding="utf-8",
    )


class TestReviewSandboxUnit(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load_module()
        self.tmp = Path(tempfile.mkdtemp(prefix="devcraft-test-rs-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_autonomy_gate_fail_closed(self) -> None:
        missing = self.tmp / "missing.toml"
        with self.assertRaises(PermissionError):
            self.mod.check_test_autonomy(missing, allow_test_flag=False)
        cfg, policy = self.mod.check_test_autonomy(missing, allow_test_flag=True)
        self.assertIsNone(cfg)
        self.assertEqual(policy, "missing-config-override")

        confirm_cfg = self.tmp / "confirm.toml"
        _write_worker_toml(confirm_cfg, read_and_test="confirm")
        with self.assertRaises(PermissionError):
            self.mod.check_test_autonomy(confirm_cfg, allow_test_flag=False)
        _, policy = self.mod.check_test_autonomy(confirm_cfg, allow_test_flag=True)
        self.assertEqual(policy, "confirm")

        auto_cfg = self.tmp / "auto.toml"
        _write_worker_toml(auto_cfg, read_and_test="auto")
        _, policy = self.mod.check_test_autonomy(auto_cfg, allow_test_flag=False)
        self.assertEqual(policy, "auto")

    def test_disjoint_path_and_outfile_validation(self) -> None:
        repo = self.tmp / "repo"
        repo.mkdir()
        nested = repo / "scratch"
        with self.assertRaises(ValueError):
            self.mod.validate_disjoint_paths(repo, nested, None)
        with self.assertRaises(ValueError):
            self.mod.validate_disjoint_paths(repo, self.tmp, None)

        sym_scratch = self.tmp / "sym_scratch"
        real_scratch = self.tmp / "real_scratch"
        real_scratch.mkdir()
        sym_scratch.symlink_to(real_scratch)
        with self.assertRaises(ValueError):
            self.mod.validate_disjoint_paths(repo, sym_scratch, None)

        # out_file inside repo or scratch must be rejected
        with self.assertRaises(ValueError):
            self.mod.validate_out_file(
                repo / "out.md",
                repo_real=repo.resolve(),
                scratch_real=real_scratch.resolve(),
                git_real=None,
            )
        with self.assertRaises(ValueError):
            self.mod.validate_out_file(
                real_scratch / "out.md",
                repo_real=repo.resolve(),
                scratch_real=real_scratch.resolve(),
                git_real=None,
            )

    def test_bwrap_exec_mount_order_pytest_addopts_and_flags(self) -> None:
        repo = self.tmp / "repo"
        git_common = self.tmp / "main_git"
        scratch = self.tmp / "scratch"
        ro_cache = self.tmp / "warm_cache"
        for d in (repo, git_common, scratch, ro_cache):
            d.mkdir()

        argv = self.mod.build_bwrap_exec_cmd(
            bwrap_bin="/usr/bin/bwrap",
            repo=repo,
            scratch=scratch,
            git_common_dir=git_common,
            ro_caches=(ro_cache,),
            allow_net=False,
            pass_env=("CUSTOM_FLAG",),
            host_env={
                "PATH": "/usr/bin:/bin",
                "CUSTOM_FLAG": "1",
                "SECRET_KEY": "nope",
            },
            cmd=["python3", "-m", "unittest"],
        )
        # Verify exact mount precedence: --tmpfs /var/tmp < repo RO < git_common RO < ro_cache RO < scratch RW
        var_tmp_idx = argv.index("/var/tmp")
        repo_ro_idx = argv.index(str(repo.resolve()))
        git_ro_idx = argv.index(str(git_common.resolve()))
        cache_ro_idx = argv.index(str(ro_cache.resolve()))
        scratch_bind_idx = argv.index("--bind")
        self.assertLess(var_tmp_idx, repo_ro_idx)
        self.assertLess(repo_ro_idx, git_ro_idx)
        self.assertLess(git_ro_idx, cache_ro_idx)
        self.assertLess(cache_ro_idx, scratch_bind_idx)
        self.assertIn("--unshare-net", argv)
        self.assertIn("--clearenv", argv)
        self.assertIn("CUSTOM_FLAG", argv)
        self.assertNotIn("SECRET_KEY", argv)
        self.assertIn("PYTEST_ADDOPTS", argv)
        addopts_val = argv[argv.index("PYTEST_ADDOPTS") + 1]
        self.assertIn("cache_dir=", addopts_val)
        self.assertIn("--basetemp=", addopts_val)

    def test_codex_launch_deterministic_shared_root_check_and_safe_cmd(self) -> None:
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")
        cfg = self.mod.load_worker_config(cfg_path)

        shared_root = self.tmp / "shared_tmp"
        shared_root.mkdir()
        repo_in_shared = shared_root / "repo"
        repo_in_shared.mkdir()
        safe_repo = self.tmp / "safe_workspace" / "repo"
        safe_repo.mkdir(parents=True)
        scratch = self.tmp / "scratch"
        scratch.mkdir()
        out_file = self.tmp / "reports" / "out.md"

        with mock.patch.object(self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (shared_root,)):
            with self.assertRaises(ValueError):
                self.mod.build_review_runner_cmd(
                    "codex_rev",
                    cfg["runners"]["codex_rev"],
                    repo=repo_in_shared,
                    scratch=scratch,
                    out_file=out_file,
                    prompt="[DEVCRAFT-RELAY-ENVELOPE]\nRole: READ_ONLY_REVIEWER",
                )

            adapter, argv, extra_env, cwd = self.mod.build_review_runner_cmd(
                "codex_rev",
                cfg["runners"]["codex_rev"],
                repo=safe_repo,
                scratch=scratch,
                out_file=out_file,
                prompt="[DEVCRAFT-RELAY-ENVELOPE]\nRole: READ_ONLY_REVIEWER",
            )
            self.assertEqual(adapter, "codex")
            self.assertEqual(cwd, scratch.resolve())
            self.assertIn("--skip-git-repo-check", argv)
            self.assertIn("workspace-write", argv)
            self.assertIn(str(out_file.resolve()), argv)
            self.assertEqual(extra_env["http_proxy"], "http://127.0.0.1:7890")

    def test_dsh_launch_isolates_cordis_checks_dsh_home_overlap_and_preserves_sessions(
        self,
    ) -> None:
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")
        cfg = self.mod.load_worker_config(cfg_path)

        fake_home = self.tmp / "fake_dsh"
        (fake_home / "profiles" / "headless").mkdir(parents=True)
        (fake_home / "profiles" / "headless" / "cordis.yml").write_text(
            "v: 1\n", encoding="utf-8"
        )
        (fake_home / "sessions").mkdir()
        (fake_home / ".credentials.yaml").write_text("k: v\n", encoding="utf-8")

        scratch = self.tmp / "scratch"
        scratch.mkdir()
        out_file = self.tmp / "reports" / "dsh_out.md"
        dsh_home, sessions_dir = self.mod.provision_review_dsh_home(
            scratch / "dsh_home", source_dsh_home=fake_home, persist_sessions=True
        )
        self.assertTrue((dsh_home / "profiles" / "headless" / "cordis.yml").is_file())
        self.assertFalse(
            (dsh_home / "profiles" / "headless" / "cordis.yml").is_symlink()
        )
        self.assertTrue((dsh_home / "sessions").is_symlink())
        self.assertEqual(sessions_dir, (fake_home / "sessions").resolve())

        repo = self.tmp / "repo"
        repo.mkdir()
        # Reject dsh_home overlapping repo
        with self.assertRaises(ValueError):
            self.mod.build_review_runner_cmd(
                "dsh_rev",
                cfg["runners"]["dsh_rev"],
                repo=repo,
                scratch=scratch,
                out_file=out_file,
                prompt="[DEVCRAFT-RELAY-ENVELOPE]\nRole: READ_ONLY_REVIEWER",
                bwrap_bin="/usr/bin/bwrap",
                dsh_home=repo / "sub_dsh",
            )

        adapter, argv, extra_env, cwd = self.mod.build_review_runner_cmd(
            "dsh_rev",
            cfg["runners"]["dsh_rev"],
            repo=repo,
            scratch=scratch,
            out_file=out_file,
            prompt="[DEVCRAFT-RELAY-ENVELOPE]\nRole: READ_ONLY_REVIEWER",
            bwrap_bin="/usr/bin/bwrap",
            dsh_home=dsh_home,
            dsh_sessions_dir=sessions_dir,
        )
        self.assertEqual(adapter, "dsh")
        self.assertEqual(cwd, repo.resolve())
        self.assertEqual(argv[0], "/usr/bin/bwrap")
        self.assertNotIn("--unshare-net", argv)
        self.assertIn(str(sessions_dir), argv)
        self.assertEqual(extra_env["DSH_PERMISSION_MODE"], "workspace-write")
        self.assertEqual(extra_env["DSH_HOME"], str(dsh_home.resolve()))

    def test_env_unwrapping_and_codex_override_rejections(self) -> None:
        self.assertEqual(
            self.mod._parse_codex_config_override('model_reasoning_effort="max"'),
            'model_reasoning_effort="max"',
        )
        for tier in ("default", "fast", "flex", "priority"):
            self.assertEqual(
                self.mod._parse_codex_config_override(f'service_tier="{tier}"'),
                f'service_tier="{tier}"',
            )
            self.assertEqual(
                self.mod._parse_codex_config_override(f"service_tier={tier}"),
                f'service_tier="{tier}"',
            )
        with self.assertRaises(ValueError):
            self.mod._parse_codex_config_override("model_reasoning_effort=ultra")
        with self.assertRaises(ValueError):
            self.mod._parse_codex_config_override("service_tier=turbo")
        with self.assertRaises(ValueError):
            self.mod._parse_codex_config_override('service_tier=""priority""')

        repo = self.tmp / "codex_dual_repo"
        repo.mkdir()
        scratch = self.tmp / "codex_dual_scratch"
        scratch.mkdir()
        out_file = self.tmp / "codex_dual_out.md"
        with mock.patch.object(
            self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
        ):
            adapter, cmd_dual, _, _ = self.mod.build_review_runner_cmd(
                "codex_dual",
                {
                    "command": "codex",
                    "read_only_args": [
                        "exec",
                        "--ephemeral",
                        "-s",
                        "read-only",
                        "-m",
                        "gpt-6.3-astra",
                        "--config",
                        'model_reasoning_effort="xhigh"',
                        "-c",
                        'service_tier="priority"',
                    ],
                },
                repo=repo,
                scratch=scratch,
                prompt="review",
                out_file=out_file,
            )
            self.assertEqual(adapter, "codex")
            cfg_pairs = [
                (cmd_dual[idx], cmd_dual[idx + 1])
                for idx in range(len(cmd_dual) - 1)
                if cmd_dual[idx] == "-c"
            ]
            self.assertEqual(
                cfg_pairs,
                [
                    ("-c", 'model_reasoning_effort="xhigh"'),
                    ("-c", 'service_tier="priority"'),
                ],
            )
            for dup_args in (
                [
                    "exec",
                    "--config",
                    'service_tier="priority"',
                    "-c",
                    'service_tier="default"',
                ],
                [
                    "exec",
                    "-c",
                    'model_reasoning_effort="high"',
                    "--config",
                    'model_reasoning_effort="max"',
                ],
            ):
                with self.assertRaises(ValueError):
                    self.mod.build_review_runner_cmd(
                        "codex_dup_cfg",
                        {"command": "codex", "read_only_args": dup_args},
                        repo=repo,
                        scratch=scratch,
                        prompt="review",
                        out_file=out_file,
                    )
        with self.assertRaises(ValueError):
            self.mod._unwrap_env_command("env", ["SECRET=1", "codex", "exec"])
        with self.assertRaises(ValueError):
            self.mod._unwrap_env_command(
                "env", ["http_proxy=http://user:pass@127.0.0.1:7890", "codex", "exec"]
            )
        with self.assertRaises(ValueError):
            self.mod._unwrap_env_command(
                "env",
                [
                    "http_proxy=http://127.0.0.1:7890",
                    "HTTP_PROXY=http://127.0.0.1:9999",
                    "codex",
                    "exec",
                ],
            )
        with self.assertRaises(ValueError):
            self.mod._unwrap_env_command(
                "env", ["DSH_PERMISSION_MODE=read-only", "codex", "exec"]
            )
        with self.assertRaises(ValueError):
            self.mod._parse_codex_config_override("sandbox_mode=danger-full-access")

    def test_cli_nested_scratch_fails_closed_with_zero_repo_mutation(self) -> None:
        repo = self.tmp / "repo"
        repo.mkdir()
        _init_git_repo(repo)
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")
        prompt = self.tmp / "prompt.txt"
        prompt.write_text("hello", encoding="utf-8")
        out_file = self.tmp / "out.md"

        # Both `exec` and `launch` must fail BEFORE creating repo/evil
        for sub_args in (
            [
                "exec",
                "--repo",
                str(repo),
                "--scratch",
                str(repo / "evil_exec"),
                "--",
                "/bin/true",
            ],
            [
                "launch",
                "--repo",
                str(repo),
                "--runner",
                "dsh_rev",
                "--prompt-file",
                str(prompt),
                "--out-file",
                str(out_file),
                "--scratch",
                str(repo / "evil_launch"),
            ],
        ):
            proc = subprocess.run(
                [sys.executable, str(SANDBOX_SCRIPT), "--config", str(cfg_path)]
                + sub_args,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse((repo / "evil_exec").exists())
        self.assertFalse((repo / "evil_launch").exists())

    def test_mocked_launch_delivers_full_report_with_relative_out_file(self) -> None:
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")
        safe_repo = self.tmp / "safe_repo"
        safe_repo.mkdir()
        _init_git_repo(safe_repo)
        prompt = self.tmp / "prompt.txt"
        prompt.write_text("review this", encoding="utf-8")
        caller_cwd = self.tmp / "caller_cwd"
        caller_cwd.mkdir()
        long_report = "STATUS: OK\n" + ("finding line\n" * 120)
        self.assertGreater(len(long_report), 800)

        old_cwd = Path.cwd()
        os.chdir(caller_cwd)
        self.addCleanup(os.chdir, old_cwd)

        # 1. Mocked codex launch writes to resolved -o path outside scratch
        def fake_codex_stream(
            exec_cmd, *, cwd, env, timeout_s, stdout_path, stderr_path
        ):
            out_path = Path(exec_cmd[exec_cmd.index("-o") + 1])
            self.assertTrue(out_path.is_absolute())
            out_path.write_text(long_report, encoding="utf-8")
            stdout_path.write_text(long_report, encoding="utf-8")
            stderr_path.write_text("", encoding="utf-8")
            return 0, False, False, 0.05

        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(
                self.mod, "_run_streaming_with_timeout", side_effect=fake_codex_stream
            ),
        ):
            rc = self.mod.main(
                [
                    "--config",
                    str(cfg_path),
                    "launch",
                    "--repo",
                    str(safe_repo),
                    "--runner",
                    "codex_rev",
                    "--prompt-file",
                    str(prompt),
                    "--out-file",
                    "rel_codex.md",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(
                (caller_cwd / "rel_codex.md").read_text(encoding="utf-8"), long_report
            )

        # 2. Mocked dsh launch delivers full stdout (>800 chars) to relative out_file
        def fake_dsh_stream(exec_cmd, *, cwd, env, timeout_s, stdout_path, stderr_path):
            stdout_path.write_text(long_report, encoding="utf-8")
            stderr_path.write_text("", encoding="utf-8")
            return 0, False, False, 0.05

        with (
            mock.patch.object(self.mod.shutil, "which", return_value="/usr/bin/bwrap"),
            mock.patch.object(
                self.mod, "_run_streaming_with_timeout", side_effect=fake_dsh_stream
            ),
        ):
            rc = self.mod.main(
                [
                    "--config",
                    str(cfg_path),
                    "launch",
                    "--repo",
                    str(safe_repo),
                    "--runner",
                    "dsh_rev",
                    "--prompt-file",
                    str(prompt),
                    "--out-file",
                    "rel_dsh.md",
                    "--no-persist-dsh-sessions",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(
                (caller_cwd / "rel_dsh.md").read_text(encoding="utf-8"), long_report
            )

    def test_preflight_scope_estimator_and_timeout_salvage_topologies(self) -> None:
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")
        safe_repo = self.tmp / "safe_repo"
        safe_repo.mkdir()
        _init_git_repo(safe_repo)

        # Create >2,100 added lines to trigger dsh reassessment warning while codex stays clear.
        (safe_repo / "big.py").write_text(
            "".join(f"x_{i} = {i}\n" for i in range(2100)), encoding="utf-8"
        )
        rep_dsh = self.mod.estimate_review_scope(safe_repo, adapter_kind="dsh")
        self.assertGreaterEqual(rep_dsh["diff_lines"], 2100)
        self.assertTrue(rep_dsh["split_recommended"])
        self.assertEqual(rep_dsh["recommended_timeout_s"], 600)

        rep_codex = self.mod.estimate_review_scope(safe_repo, adapter_kind="codex")
        self.assertFalse(rep_codex["split_recommended"])
        self.assertEqual(rep_codex["recommended_timeout_s"], 900)

        # Preflight validates verify_seconds headroom, bad base_ref, non-git dir, and unborn HEAD.
        rep_verify = self.mod.estimate_review_scope(
            safe_repo, adapter_kind="codex", verify_seconds=750
        )
        self.assertTrue(rep_verify["split_recommended"])
        with self.assertRaises(ValueError):
            self.mod.estimate_review_scope(safe_repo, base_ref="no-such-ref")
        non_git = self.tmp / "not_a_repo"
        non_git.mkdir()
        with self.assertRaises(ValueError):
            self.mod.estimate_review_scope(non_git)

        unborn = self.tmp / "unborn_repo"
        unborn.mkdir()
        subprocess.run(["git", "init", "-q", str(unborn)], check=True)
        (unborn / "staged.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(unborn), "add", "staged.py"], check=True)
        (unborn / "raw.bin").write_bytes(b"\x00\x01\x02")
        rep_unborn = self.mod.estimate_review_scope(unborn, adapter_kind="dsh")
        self.assertEqual(rep_unborn["lines_added"], 2)
        self.assertEqual(rep_unborn["binary_files"], 1)

        prompt = self.tmp / "prompt.txt"
        prompt.write_text("review", encoding="utf-8")

        # Topology A: silent runner times out -> exit 124, TIMEOUT JSON, 0 partial bytes, no out_file.
        out_a = self.tmp / "timeout_silent.md"
        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(
                self.mod,
                "build_review_runner_cmd",
                return_value=(
                    "dsh",
                    [sys.executable, "-c", "import time; time.sleep(10)"],
                    {},
                    safe_repo.resolve(),
                ),
            ),
        ):
            import io
            from contextlib import redirect_stdout

            captured = io.StringIO()
            with redirect_stdout(captured):
                rc_a = self.mod.main(
                    [
                        "--config",
                        str(cfg_path),
                        "launch",
                        "--repo",
                        str(safe_repo),
                        "--runner",
                        "dsh_rev",
                        "--prompt-file",
                        str(prompt),
                        "--out-file",
                        str(out_a),
                        "--timeout",
                        "1",
                        "--no-persist-dsh-sessions",
                    ]
                )
            self.assertEqual(rc_a, 124)
            data_a = json.loads(captured.getvalue())
            self.assertEqual(data_a["status"], "TIMEOUT")
            self.assertTrue(data_a["timed_out"])
            self.assertFalse(data_a["report_delivered"])
            self.assertTrue(data_a["repo_unchanged"])
            self.assertEqual(data_a["partial_bytes"], 0)
            self.assertFalse(out_a.exists())

        # Topology B: streaming runner writes partial findings + spawns grandchild before timeout.
        out_b = self.tmp / "timeout_stream.md"
        grandchild_pid_file = self.tmp / "gc.pid"
        stream_code = (
            "import subprocess, sys, time; from pathlib import Path; "
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
            f"Path({str(grandchild_pid_file)!r}).write_text(str(p.pid)); "
            "sys.stdout.write('PARTIAL_FINDING_LINE\\n'); sys.stdout.flush(); "
            "time.sleep(10)"
        )
        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(
                self.mod,
                "build_review_runner_cmd",
                return_value=(
                    "dsh",
                    [sys.executable, "-c", stream_code],
                    {},
                    safe_repo.resolve(),
                ),
            ),
        ):
            captured_b = io.StringIO()
            with redirect_stdout(captured_b):
                rc_b = self.mod.main(
                    [
                        "--config",
                        str(cfg_path),
                        "launch",
                        "--repo",
                        str(safe_repo),
                        "--runner",
                        "dsh_rev",
                        "--prompt-file",
                        str(prompt),
                        "--out-file",
                        str(out_b),
                        "--timeout",
                        "1",
                        "--no-persist-dsh-sessions",
                    ]
                )
            self.assertEqual(rc_b, 124)
            data_b = json.loads(captured_b.getvalue())
            self.assertEqual(data_b["status"], "TIMEOUT")
            self.assertFalse(data_b["report_delivered"])
            self.assertGreater(data_b["partial_bytes"], 0)
            self.assertTrue(data_b["repo_unchanged"])
            self.assertFalse(out_b.exists())
            partial_p = Path(data_b["partial_stdout_path"])
            self.assertIn("PARTIAL_FINDING_LINE", partial_p.read_text(encoding="utf-8"))
            if os.name == "posix" and grandchild_pid_file.exists():
                gc_pid = int(grandchild_pid_file.read_text(encoding="utf-8").strip())
                with self.assertRaises(ProcessLookupError):
                    os.kill(gc_pid, 0)

        # Topology C: codex writes draft to private staged out_file before timeout -> segregated to .partial.
        out_c = self.tmp / "timeout_codex.md"

        def build_codex_partial_cmd(
            runner_id, runner_cfg, *, repo, scratch, prompt, out_file, **kwargs
        ):
            code = (
                f"import time; from pathlib import Path; "
                f"Path({str(out_file)!r}).write_text('UNFINISHED_DRAFT'); "
                "time.sleep(10)"
            )
            return ("codex", [sys.executable, "-c", code], {}, safe_repo.resolve())

        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(
                self.mod, "build_review_runner_cmd", side_effect=build_codex_partial_cmd
            ),
        ):
            captured_c = io.StringIO()
            with redirect_stdout(captured_c):
                rc_c = self.mod.main(
                    [
                        "--config",
                        str(cfg_path),
                        "launch",
                        "--repo",
                        str(safe_repo),
                        "--runner",
                        "codex_rev",
                        "--prompt-file",
                        str(prompt),
                        "--out-file",
                        str(out_c),
                        "--timeout",
                        "1",
                    ]
                )
            self.assertEqual(rc_c, 124)
            data_c = json.loads(captured_c.getvalue())
            self.assertEqual(data_c["status"], "TIMEOUT")
            self.assertFalse(data_c["report_delivered"])
            self.assertFalse(out_c.exists())
            self.assertEqual(
                Path(data_c["partial_out_file_path"]).read_text(encoding="utf-8"),
                "UNFINISHED_DRAFT",
            )

        # Topology D: non-zero runner exit must NOT publish stdout to --out-file.
        out_d = self.tmp / "error_dsh.md"
        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(
                self.mod,
                "build_review_runner_cmd",
                return_value=(
                    "dsh",
                    [
                        sys.executable,
                        "-c",
                        "print('CRASH_OUTPUT'); raise SystemExit(1)",
                    ],
                    {},
                    safe_repo.resolve(),
                ),
            ),
        ):
            captured_d = io.StringIO()
            with redirect_stdout(captured_d):
                rc_d = self.mod.main(
                    [
                        "--config",
                        str(cfg_path),
                        "launch",
                        "--repo",
                        str(safe_repo),
                        "--runner",
                        "dsh_rev",
                        "--prompt-file",
                        str(prompt),
                        "--out-file",
                        str(out_d),
                        "--timeout",
                        "5",
                        "--no-persist-dsh-sessions",
                    ]
                )
            self.assertEqual(rc_d, 1)
            data_d = json.loads(captured_d.getvalue())
            self.assertEqual(data_d["status"], "ERROR")
            self.assertFalse(data_d["report_delivered"])
            self.assertFalse(out_d.exists())
            self.assertIn(
                "CRASH_OUTPUT",
                Path(data_d["partial_stdout_path"]).read_text(encoding="utf-8"),
            )

        # Topology E: external wrapper SIGTERM -> CANCELLED (exit 143), process group killed, no out_file.
        if os.name == "posix":
            out_e = self.tmp / "cancelled_dsh.md"
            ready_flag = self.tmp / "cancel_ready.flag"
            cancel_code = (
                "import sys, time; from pathlib import Path; "
                "sys.stdout.write('CANCELLED_PARTIAL\\n'); sys.stdout.flush(); "
                f"Path({str(ready_flag)!r}).write_text('ready'); "
                "time.sleep(10)"
            )

            def _send_sigterm_when_ready() -> None:
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if ready_flag.exists():
                        os.kill(os.getpid(), signal.SIGTERM)
                        return
                    time.sleep(0.05)

            sig_thread = threading.Thread(target=_send_sigterm_when_ready, daemon=True)
            with (
                mock.patch.object(
                    self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
                ),
                mock.patch.object(
                    self.mod,
                    "build_review_runner_cmd",
                    return_value=(
                        "dsh",
                        [sys.executable, "-c", cancel_code],
                        {},
                        safe_repo.resolve(),
                    ),
                ),
            ):
                sig_thread.start()
                captured_e = io.StringIO()
                with redirect_stdout(captured_e):
                    rc_e = self.mod.main(
                        [
                            "--config",
                            str(cfg_path),
                            "launch",
                            "--repo",
                            str(safe_repo),
                            "--runner",
                            "dsh_rev",
                            "--prompt-file",
                            str(prompt),
                            "--out-file",
                            str(out_e),
                            "--timeout",
                            "10",
                            "--no-persist-dsh-sessions",
                        ]
                    )
                sig_thread.join(timeout=2.0)
            self.assertEqual(rc_e, 143)
            data_e = json.loads(captured_e.getvalue())
            self.assertEqual(data_e["status"], "CANCELLED")
            self.assertTrue(data_e["cancelled"])
            self.assertFalse(data_e["timed_out"])
            self.assertFalse(data_e["report_delivered"])
            self.assertTrue(data_e["repo_unchanged"])
            self.assertFalse(out_e.exists())
            self.assertIn(
                "CANCELLED_PARTIAL",
                Path(data_e["partial_stdout_path"]).read_text(encoding="utf-8"),
            )


@unittest.skipUnless(_bwrap_available(), "bwrap user-namespace sandbox unavailable")
class TestReviewSandboxLiveBwrap(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="devcraft-live-rs-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_probe_passes_on_repo_and_linked_worktree(self) -> None:
        main_repo = self.tmp / "main_repo"
        main_repo.mkdir()
        _init_git_repo(main_repo)
        wt_repo = self.tmp / "linked_wt"
        subprocess.run(
            [
                "git",
                "-C",
                str(main_repo),
                "worktree",
                "add",
                "--detach",
                str(wt_repo),
                "HEAD",
            ],
            capture_output=True,
            check=True,
        )
        self.addCleanup(
            subprocess.run,
            [
                "git",
                "-C",
                str(main_repo),
                "worktree",
                "remove",
                "--force",
                str(wt_repo),
            ],
            capture_output=True,
            check=False,
        )
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")

        for target in (main_repo, wt_repo):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SANDBOX_SCRIPT),
                    "--config",
                    str(cfg_path),
                    "probe",
                    "--repo",
                    str(target),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["supported"])
            self.assertEqual(payload["mode"], "REPO_RO+PRIVATE_SCRATCH")
            self.assertTrue(all(payload["checks"].values()), payload)

    def test_exec_enforces_ro_repo_sanitized_env_unshared_net_and_dirty_visibility(
        self,
    ) -> None:
        repo = self.tmp / "repo"
        repo.mkdir()
        _init_git_repo(repo)
        (repo / "mod.py").write_text(
            "def add(a, b):\n    return a + b + 1\n", encoding="utf-8"
        )
        (repo / "untracked.txt").write_text("dirty-ok", encoding="utf-8")

        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        self.addCleanup(listener.close)

        env = os.environ.copy()
        env["DEVCRAFT_TEST_SECRET"] = "must-not-leak"

        script = (
            "import json, os, pathlib, socket, sys\n"
            "import mod\n"
            "res = {}\n"
            "res['dirty_add'] = mod.add(2, 3)\n"
            "res['untracked'] = pathlib.Path('untracked.txt').read_text()\n"
            "res['secret_present'] = 'DEVCRAFT_TEST_SECRET' in os.environ\n"
            "try:\n"
            "    pathlib.Path('should_fail.txt').write_text('x')\n"
            "    res['repo_blocked'] = False\n"
            "except OSError:\n"
            "    res['repo_blocked'] = True\n"
            "scratch_poc = pathlib.Path(os.environ['DEVCRAFT_REVIEW_SCRATCH']) / 'poc.py'\n"
            "scratch_poc.write_text('assert True\\n')\n"
            "res['scratch_ok'] = scratch_poc.is_file()\n"
            "s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "s.settimeout(0.2)\n"
            "try:\n"
            "    s.connect(('127.0.0.1', int(sys.argv[1])))\n"
            "    res['net_blocked'] = False\n"
            "except OSError:\n"
            "    res['net_blocked'] = True\n"
            "finally:\n"
            "    s.close()\n"
            "print(json.dumps(res))\n"
        )
        proc = subprocess.run(
            [
                sys.executable,
                str(SANDBOX_SCRIPT),
                "--config",
                str(cfg_path),
                "exec",
                "--repo",
                str(repo),
                "--",
                sys.executable,
                "-c",
                script,
                str(port),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["dirty_add"], 6)
        self.assertEqual(out["untracked"], "dirty-ok")
        self.assertFalse(out["secret_present"])
        self.assertTrue(out["repo_blocked"])
        self.assertTrue(out["scratch_ok"])
        self.assertTrue(out["net_blocked"])
        self.assertFalse((repo / "__pycache__").exists())

    def test_exec_fails_nonzero_on_concurrent_host_drift_git_and_non_git(self) -> None:
        cfg_path = self.tmp / "worker.toml"
        _write_worker_toml(cfg_path, read_and_test="auto")

        git_repo = self.tmp / "drift_git"
        git_repo.mkdir()
        _init_git_repo(git_repo)

        plain_dir = self.tmp / "drift_plain"
        plain_dir.mkdir()
        (plain_dir / "a.txt").write_text("v1", encoding="utf-8")

        for target in (git_repo, plain_dir):
            marker = target / "concurrent_edit.txt"
            proc = subprocess.Popen(
                [
                    sys.executable,
                    str(SANDBOX_SCRIPT),
                    "--config",
                    str(cfg_path),
                    "exec",
                    "--repo",
                    str(target),
                    "--",
                    sys.executable,
                    "-c",
                    "import time; print('READY', flush=True); time.sleep(0.25)",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            assert proc.stdout is not None and proc.stderr is not None
            try:
                ready_line = proc.stdout.readline().strip()
                if ready_line != "READY":
                    self.fail(
                        f"expected READY, got {ready_line!r}: {proc.stderr.read()}"
                    )
                marker.write_text("drifted", encoding="utf-8")
                _, stderr = proc.communicate(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
            self.assertEqual(proc.returncode, 3, stderr)
            self.assertIn("drifted", stderr)


if __name__ == "__main__":
    unittest.main()
