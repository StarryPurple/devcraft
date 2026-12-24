"""Unit and live-sandbox tests for `skills/collab/relay-review/scripts/review_sandbox.py`."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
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
        with self.assertRaises(ValueError):
            self.mod._parse_codex_config_override("model_reasoning_effort=ultra")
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

        real_run = subprocess.run

        # 1. Mocked codex launch writes to resolved -o path outside scratch
        def fake_codex_run(argv, **kwargs):
            if argv and argv[0] == "git":
                return real_run(argv, **kwargs)
            out_path = Path(argv[argv.index("-o") + 1])
            self.assertTrue(out_path.is_absolute())
            out_path.write_text(long_report, encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, stdout=long_report, stderr="")

        with (
            mock.patch.object(
                self.mod, "CODEX_SHARED_WRITABLE_ROOTS", (self.tmp / "other_tmp",)
            ),
            mock.patch.object(self.mod.subprocess, "run", side_effect=fake_codex_run),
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
        def fake_dsh_run(argv, **kwargs):
            if argv and argv[0] == "git":
                return real_run(argv, **kwargs)
            return subprocess.CompletedProcess(argv, 0, stdout=long_report, stderr="")

        with (
            mock.patch.object(self.mod.shutil, "which", return_value="/usr/bin/bwrap"),
            mock.patch.object(self.mod.subprocess, "run", side_effect=fake_dsh_run),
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

            def mutate_later(path: Path = marker) -> None:
                time.sleep(0.15)
                path.write_text("drifted", encoding="utf-8")

            t = threading.Thread(target=mutate_later)
            t.start()
            proc = subprocess.run(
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
                    "import time; time.sleep(0.4)",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            t.join()
            self.assertEqual(proc.returncode, 3, proc.stderr)
            self.assertIn("drifted", proc.stderr)


if __name__ == "__main__":
    unittest.main()
