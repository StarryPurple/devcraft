#!/usr/bin/env python3
"""Cross-kit interoperability, installer, worker-bind, and SDK contract tests for devcraft."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]

REPO_ROOT = Path(__file__).resolve().parents[2]
SDK_SRC = REPO_ROOT / "sdks" / "python" / "src"
sys.path.insert(0, str(SDK_SRC))

import devcraft_env  # noqa: E402

EXPLICIT_ONLY_SKILLS = {
    "devcraft-worker-bind",
    "dialog-align",
    "dialog-grill",
    "dialog-spar",
    "dialog-explain",
    "dialog-brief",
}


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.setdefault("GIT_AUTHOR_NAME", "Test User")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Test User")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.com")
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )


class TestDevcraftInterop(unittest.TestCase):
    def test_lockstep_version_and_sdk_self_containment(self) -> None:
        pyproject_path = REPO_ROOT / "sdks" / "python" / "pyproject.toml"
        pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["name"], "devcraft-env")
        sdk_version = pyproject["project"]["version"]
        self.assertEqual(sdk_version, "0.2.0")
        self.assertEqual(sdk_version, devcraft_env.__version__)
        self.assertEqual(pyproject["project"]["requires-python"], ">=3.10")
        self.assertEqual(
            pyproject["project"]["dependencies"],
            ['tomli>=2.0.1; python_version < "3.11"'],
        )

        # Readme referenced by pyproject.toml must exist inside sdks/python/ (no parent traversal).
        readme = pyproject["project"]["readme"]
        self.assertNotIn("..", readme)
        self.assertTrue((REPO_ROOT / "sdks" / "python" / readme).is_file())

        # Language-agnostic root must not have a root pyproject.toml or legacy split config files.
        self.assertFalse((REPO_ROOT / "pyproject.toml").exists())
        self.assertFalse((REPO_ROOT / "docs-check.conf").exists())
        self.assertFalse((REPO_ROOT / "env-contract.toml").exists())

        # Lockstep version matches .config/devcraft.toml [docs].kit_version and check-docs.sh --version.
        repo_cfg_path = REPO_ROOT / ".config" / "devcraft.toml"
        self.assertTrue(repo_cfg_path.is_file())
        repo_cfg = tomllib.loads(repo_cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(repo_cfg["schema_version"], 1)
        self.assertEqual(repo_cfg["docs"]["kit_version"], sdk_version)

        ver_proc = subprocess.run(
            [str(REPO_ROOT / "gates" / "check-docs.sh"), "--version"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn(sdk_version, ver_proc.stdout.strip())

    def test_skills_structure_no_parent_traversal_and_frontmatter(self) -> None:
        pillars = ("docs", "codebase", "env", "collab", "research", "devcraft")
        seen_names: set[str] = set()
        for pillar in pillars:
            pillar_dir = REPO_ROOT / "skills" / pillar
            self.assertTrue(pillar_dir.is_dir(), msg=f"missing pillar {pillar}")
            skill_dirs = sorted(p for p in pillar_dir.iterdir() if p.is_dir())
            self.assertGreater(len(skill_dirs), 0)
            for skill_dir in skill_dirs:
                manifest = skill_dir / "SKILL.md"
                self.assertTrue(manifest.is_file(), msg=f"missing {manifest}")
                text = manifest.read_text(encoding="utf-8")
                match = re.search(
                    r"^name:\s*([A-Za-z0-9_-]+)\s*$", text, flags=re.MULTILINE
                )
                self.assertIsNotNone(
                    match, msg=f"missing frontmatter name in {manifest}"
                )
                assert match is not None
                skill_name = match.group(1)
                self.assertEqual(skill_name, skill_dir.name)
                self.assertNotIn(skill_name, seen_names)
                seen_names.add(skill_name)

                if skill_name in EXPLICIT_ONLY_SKILLS:
                    self.assertRegex(
                        text,
                        r"(?m)^disable-model-invocation:\s*true\s*$",
                        msg=f"{skill_name} must disable implicit model invocation in SKILL.md",
                    )
                    openai_yaml = skill_dir / "agents" / "openai.yaml"
                    self.assertTrue(openai_yaml.is_file(), msg=f"missing {openai_yaml}")
                    self.assertRegex(
                        openai_yaml.read_text(encoding="utf-8"),
                        r"(?m)^\s*allow_implicit_invocation:\s*false\s*$",
                        msg=f"{skill_name} must disable implicit invocation in agents/openai.yaml",
                    )
                else:
                    self.assertNotRegex(
                        text,
                        r"(?m)^disable-model-invocation:\s*true\s*$",
                    )
                    openai_yaml = skill_dir / "agents" / "openai.yaml"
                    if openai_yaml.is_file():
                        self.assertRegex(
                            openai_yaml.read_text(encoding="utf-8"),
                            r"(?m)^\s*allow_implicit_invocation:\s*true\s*$",
                            msg=f"{skill_name} must allow implicit invocation in agents/openai.yaml",
                        )

                for md_file in skill_dir.rglob("*.md"):
                    content = md_file.read_text(encoding="utf-8")
                    self.assertNotIn(
                        "../",
                        content,
                        msg=f"forbidden parent-climbing relative path in {md_file}",
                    )
        self.assertEqual(len(seen_names), 28)

    def test_zero_legacy_prefix_outside_historical_notes(self) -> None:
        legacy_pat = re.compile("bet" + "ter[-_]", re.IGNORECASE)
        legacy_camel = re.compile("Bet" + "ter(Docs|Env|Codebase)")
        exempt_prefixes = (
            REPO_ROOT / ".git",
            REPO_ROOT / ".agents" / "scratch",
            REPO_ROOT / ".agents" / "notes" / "implemented",
            REPO_ROOT / ".agents" / "notes" / "archived",
        )
        hits: list[str] = []
        for path in sorted(REPO_ROOT.rglob("*")):
            if any(path == ex or ex in path.parents for ex in exempt_prefixes):
                continue
            if "__pycache__" in path.parts or not path.is_file():
                continue
            if "bet" + "ter" in path.name.lower():
                hits.append(f"filename:{path.relative_to(REPO_ROOT)}")
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if legacy_pat.search(content) or legacy_camel.search(content):
                hits.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(hits, [], msg=f"legacy prefix remnants found: {hits}")

    def test_install_release_pruning_conflicts_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_home = tmp_path / "home"
            fake_home.mkdir()
            custom_codex = tmp_path / "custom-codex"
            # Copy repo to an ephemeral checkout to verify release links survive checkout removal.
            temp_checkout = tmp_path / "checkout"
            shutil.copytree(
                REPO_ROOT,
                temp_checkout,
                ignore=shutil.ignore_patterns(".git", "__pycache__"),
            )
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["CODEX_HOME"] = str(custom_codex)
            env.pop("DEVCRAFT_HOME", None)
            env.pop("DEVCRAFT_CONFIG", None)

            # Place an unrelated symlink that must never be deleted by install/uninstall.
            agents_skills = fake_home / ".agents" / "skills"
            agents_skills.mkdir(parents=True)
            foreign_src = tmp_path / "foreign-skill"
            foreign_src.mkdir()
            foreign_link = agents_skills / "custom-foreign"
            foreign_link.symlink_to(foreign_src)

            res_all = subprocess.run(
                [
                    "bash",
                    str(temp_checkout / "install.sh"),
                    "--mode",
                    "release",
                    "--all",
                    "--claude",
                    "--codex",
                    "--protocols",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_all.returncode, 0, msg=res_all.stderr)

            # Remove the temporary checkout; release links and staged scripts must remain valid.
            shutil.rmtree(temp_checkout)
            skill_targets = (
                fake_home / ".agents" / "skills",
                fake_home / ".claude" / "skills",
                custom_codex / "skills",
            )
            for target_dir in skill_targets:
                for sample_skill in (
                    "doc-bootstrap",
                    "codebase-init",
                    "codebase-perf",
                    "env-init",
                    "service-harness",
                    "devcraft-worker-bind",
                    "dialog-align",
                    "dialog-grill",
                    "presentation-standard",
                    "relay-review",
                    "lit-scout",
                    "devcraft-audit",
                    "devcraft-reconcile",
                ):
                    self.assertTrue(
                        (target_dir / sample_skill / "SKILL.md").is_file(),
                        msg=f"missing {sample_skill} in {target_dir}",
                    )
                for sup_tmpl in (
                    "systemd-user.service.tmpl",
                    "supervisord-user.conf.tmpl",
                    "process-compose.yaml.tmpl",
                ):
                    self.assertTrue(
                        (
                            target_dir / "service-harness" / "references" / sup_tmpl
                        ).is_file()
                    )
                offboard_ref = (
                    target_dir
                    / "devcraft-reconcile"
                    / "references"
                    / "offboard-checklists.md"
                )
                self.assertTrue(offboard_ref.is_file())
                self.assertTrue(
                    (target_dir / "codebase-perf" / "scripts" / "perf_run.py").is_file()
                )
                self.assertTrue(
                    (
                        fake_home
                        / ".local"
                        / "share"
                        / "devcraft"
                        / "templates"
                        / "codebase"
                        / "benchmark-contract.md.tmpl"
                    ).is_file()
                )
                self.assertTrue(
                    (
                        fake_home
                        / ".local"
                        / "share"
                        / "devcraft"
                        / "templates"
                        / "collab"
                        / "hooks"
                        / "antigravity"
                        / "devcraft-align-hook.py"
                    ).is_file()
                )
                offboard_text = offboard_ref.read_text(encoding="utf-8")
                for section in (
                    "Offboarding `env`",
                    "Offboarding `docs`",
                    "Offboarding `codebase`",
                    "Full Repository Offboard",
                ):
                    self.assertIn(section, offboard_text)

            proto_dir = fake_home / ".config" / "devcraft" / "protocols"
            self.assertTrue(
                (proto_dir / "collaboration" / "orchestration-invariants.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "collaboration" / "adversarial-review.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "collaboration" / "handoff-envelope.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "collaboration" / "model-profiles.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "communication" / "expression-invariants.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "communication" / "human-reporting.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "communication" / "broadcast-digest.md").is_file()
            )
            self.assertTrue(
                (proto_dir / "communication" / "technical-report.md").is_file()
            )
            runtime_home = fake_home / ".local" / "share" / "devcraft"
            self.assertTrue((runtime_home / "docs" / "tooling-grill.md").is_file())

            # Runtime sync must strip repo-development test suites from DEVCRAFT_HOME.
            self.assertFalse((runtime_home / "gates" / "conformance").exists())
            self.assertFalse((runtime_home / "gates" / "test-check-bash.sh").exists())
            self.assertFalse(
                (runtime_home / "gates" / "test-check-shadow-versions.sh").exists()
            )
            self.assertFalse((runtime_home / "sdks" / "python" / "tests").exists())
            self.assertTrue(
                (
                    runtime_home
                    / "sdks"
                    / "python"
                    / "src"
                    / "devcraft_env"
                    / "__init__.py"
                ).is_file()
            )
            staged_bind = (
                runtime_home
                / "skills"
                / "collab"
                / "devcraft-worker-bind"
                / "scripts"
                / "bind_worker.py"
            )
            staged_lit = (
                runtime_home
                / "skills"
                / "research"
                / "lit-scout"
                / "scripts"
                / "lit_query.py"
            )
            self.assertTrue(staged_bind.is_file())
            self.assertTrue(staged_lit.is_file())

            # Staged gates, bind_worker.py, and lit_query.py execute cleanly after checkout deletion.
            staged_env_help = subprocess.run(
                [str(runtime_home / "gates" / "check-env.sh"), "--help"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(staged_env_help.returncode, 0, msg=staged_env_help.stderr)
            staged_probe = subprocess.run(
                [sys.executable, str(staged_bind), "probe", "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(staged_probe.returncode, 0, msg=staged_probe.stderr)
            self.assertEqual(json.loads(staged_probe.stdout)["status"], "missing")
            staged_lit_help = subprocess.run(
                [sys.executable, str(staged_lit), "--help"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(staged_lit_help.returncode, 0, msg=staged_lit_help.stderr)

            # Re-install with --only collab,research,devcraft keeps those and prunes docs/codebase/env.
            res_collab = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--mode",
                    "release",
                    "--only",
                    "collab,research,devcraft",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_collab.returncode, 0, msg=res_collab.stderr)
            self.assertTrue((agents_skills / "dialog-grill").is_symlink())
            self.assertTrue((agents_skills / "devcraft-worker-bind").is_symlink())
            self.assertTrue((agents_skills / "lit-scout").is_symlink())
            self.assertTrue((agents_skills / "devcraft-audit").is_symlink())
            self.assertFalse((agents_skills / "doc-bootstrap").exists())
            self.assertFalse((agents_skills / "env-init").exists())
            self.assertFalse((agents_skills / "service-harness").exists())
            self.assertFalse((agents_skills / "codebase-init").exists())

            # Re-install with --only docs,devcraft prunes collab/research links while keeping foreign link.
            res_only = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--mode",
                    "release",
                    "--only",
                    "docs,devcraft",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_only.returncode, 0, msg=res_only.stderr)
            self.assertTrue((agents_skills / "doc-bootstrap").is_symlink())
            self.assertTrue((agents_skills / "devcraft-audit").is_symlink())
            self.assertFalse((agents_skills / "dialog-grill").exists())
            self.assertFalse((agents_skills / "devcraft-worker-bind").exists())
            self.assertFalse((agents_skills / "lit-scout").exists())
            self.assertTrue(foreign_link.is_symlink())

            # Non-symlink conflict must fail pre-flight without overwriting.
            conflict_dir = agents_skills / "env-init"
            conflict_dir.mkdir()
            (conflict_dir / "marker.txt").write_text("keep", encoding="utf-8")
            res_conflict = subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--only", "env"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_conflict.returncode, 0)
            self.assertEqual(
                (conflict_dir / "marker.txt").read_text(encoding="utf-8"), "keep"
            )

            # Foreign symlink with colliding skill name must also fail pre-flight without clobbering.
            colliding_foreign = agents_skills / "codebase-init"
            colliding_foreign.symlink_to(foreign_src)
            res_foreign = subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--only", "codebase"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_foreign.returncode, 0)
            self.assertEqual(os.readlink(colliding_foreign), str(foreign_src))

            # Unmanaged non-empty DEVCRAFT_HOME must be refused without deleting user files.
            unmanaged = tmp_path / "user-project"
            (unmanaged / "docs").mkdir(parents=True)
            (unmanaged / "docs" / "keep.md").write_text("precious", encoding="utf-8")
            env_unmanaged = dict(env, DEVCRAFT_HOME=str(unmanaged))
            res_unmanaged = subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--only", "docs"],
                env=env_unmanaged,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_unmanaged.returncode, 0)
            self.assertEqual(
                (unmanaged / "docs" / "keep.md").read_text(encoding="utf-8"), "precious"
            )

            # Worker profile in ~/.config/devcraft/worker.toml must survive install.sh --uninstall.
            worker_toml = fake_home / ".config" / "devcraft" / "worker.toml"
            worker_toml.parent.mkdir(parents=True, exist_ok=True)
            worker_toml.write_text(
                'schema_version = 1\nstatus = "configured"\n', encoding="utf-8"
            )

            res_un = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--uninstall",
                    "--claude",
                    "--codex",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_un.returncode, 0, msg=res_un.stderr)
            self.assertFalse((agents_skills / "doc-bootstrap").exists())
            self.assertFalse((custom_codex / "skills" / "doc-bootstrap").exists())
            self.assertFalse(proto_dir.exists())
            self.assertTrue(worker_toml.is_file())
            self.assertTrue(foreign_link.is_symlink())
            self.assertEqual(os.readlink(colliding_foreign), str(foreign_src))
            self.assertTrue((conflict_dir / "marker.txt").is_file())

    def test_install_dev_mode_provisions_shared_docs_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "dev-home"
            fake_home.mkdir()
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env.pop("DEVCRAFT_HOME", None)
            env.pop("DEVCRAFT_CONFIG", None)
            res = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--mode",
                    "dev",
                    "--only",
                    "devcraft",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue(
                (
                    fake_home
                    / ".local"
                    / "share"
                    / "devcraft"
                    / "docs"
                    / "tooling-grill.md"
                ).is_file()
            )

    def test_check_env_script_gate_and_sdk_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "consumer"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.devcraft/\n.env.local\n!.env.example\n",
                encoding="utf-8",
            )
            (repo / ".env.example").write_text("SAMPLE=1\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\nDocs: [docs/AGENTS.md](docs/AGENTS.md)\n"
                "Contract: [.config/devcraft.toml](.config/devcraft.toml)\n",
                encoding="utf-8",
            )
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            (repo / "docs").mkdir()
            (repo / "docs" / "AGENTS.md").write_text(
                "# Docs\n\nSingle tier.\n", encoding="utf-8"
            )
            (repo / ".config").mkdir()
            (repo / ".config" / "devcraft.toml").write_text(
                "schema_version = 1\n\n"
                "[docs]\n"
                'kit_version = "0.2.0"\n'
                'language_mode = "single-en"\n'
                'language_primary = "en"\n\n'
                "[docs.features]\n"
                "notes = false\n"
                "archive_seal = false\n"
                "budgets = true\n\n"
                "[docs.budgets]\n"
                '"AGENTS.md" = 80\n\n'
                "[env.resources.dataset_root]\n"
                'type = "directory"\n'
                "required = false\n"
                "sensitive = false\n\n"
                "[env.resources.api_secret]\n"
                'type = "string"\n'
                "required = false\n"
                "sensitive = true\n",
                encoding="utf-8",
            )
            (repo / "run.sh").write_text(
                "#!/usr/bin/env bash\nset -euo pipefail\necho ok\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "consumer fixture")

            # Poison CWD with a shadowing devcraft_env.py to prove check-env.sh uses -P safe path.
            (repo / "devcraft_env.py").write_text(
                'raise RuntimeError("consumer CWD must not shadow bundled SDK")\n',
                encoding="utf-8",
            )
            # All three script gates pass on the same unified consumer repo without copying scripts.
            for gate in (
                "check-docs.sh",
                "check-bash.sh",
                "check-env.sh",
                "check-shadow-versions.sh",
            ):
                proc = subprocess.run(
                    [str(REPO_ROOT / "gates" / gate)],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    msg=f"{gate} failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
                )

            # SDK helpers: unbound optional returns None; require raises BE010.
            self.assertIsNone(
                devcraft_env.optional_path("dataset_root", repo_root=repo)
            )
            with self.assertRaises(devcraft_env.DevcraftEnvError) as ctx:
                devcraft_env.require_path("dataset_root", repo_root=repo)
            self.assertEqual(ctx.exception.code, "BE010")

            # Bound dataset_root resolves cleanly even when an unrelated resource has a broken binding.
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            devcraft_env.write_profile_atomic(
                repo / ".devcraft" / "profiles" / "default.toml",
                "schema_version = 1\n"
                f'[bindings.dataset_root]\nstrategy = "local-path"\npath = "{data_dir}"\n'
                f'[bindings.api_secret]\nstrategy = "local-path"\npath = "{data_dir}"\n',
                anchor=repo,
            )
            self.assertEqual(
                devcraft_env.require_path("dataset_root", repo_root=repo),
                data_dir.resolve(),
            )
            self.assertEqual(
                devcraft_env.optional_path("dataset_root", repo_root=repo),
                data_dir.resolve(),
            )

            # gates/check-env.sh resolve prints bound path and refuses sensitive/string resources.
            res_ok = subprocess.run(
                [
                    str(REPO_ROOT / "gates" / "check-env.sh"),
                    "resolve",
                    "dataset_root",
                    "--repo-root",
                    str(repo),
                ],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, msg=res_ok.stderr)
            self.assertEqual(res_ok.stdout.strip(), str(data_dir.resolve()))

            secret_val = "sk-must-never-leak-resolve-999"
            secret_env = dict(os.environ, MY_SECRET=secret_val)
            devcraft_env.write_profile_atomic(
                repo / ".devcraft" / "profiles" / "default.toml",
                "schema_version = 1\n"
                f'[bindings.dataset_root]\nstrategy = "local-path"\npath = "{data_dir}"\n'
                '[bindings.api_secret]\nstrategy = "ambient"\nvar = "MY_SECRET"\n',
                anchor=repo,
            )
            res_sec = subprocess.run(
                [
                    str(REPO_ROOT / "gates" / "check-env.sh"),
                    "resolve",
                    "api_secret",
                    "--repo-root",
                    str(repo),
                ],
                cwd=repo,
                env=secret_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_sec.returncode, 0)
            self.assertNotIn(secret_val, res_sec.stdout)
            self.assertNotIn(secret_val, res_sec.stderr)

            # Starter template minimal-resolver-example.py also resolves unified .config/devcraft.toml.
            starter_res = subprocess.run(
                [
                    sys.executable,
                    str(
                        REPO_ROOT / "templates" / "env" / "minimal-resolver-example.py"
                    ),
                    "--repo-root",
                    str(repo),
                ],
                cwd=repo,
                env=secret_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(starter_res.returncode, 0, msg=starter_res.stderr)
            self.assertNotIn(secret_val, starter_res.stdout)

            # Bound optional path pointing to a missing directory must fail closed with BE015
            # in BOTH single-resource runtime resolution and doctor() (single-resolver parity).
            missing_dir = Path(tmp) / "does-not-exist"
            devcraft_env.write_profile_atomic(
                repo / ".devcraft" / "profiles" / "default.toml",
                f'schema_version = 1\n[bindings.dataset_root]\nstrategy = "local-path"\npath = "{missing_dir}"\n',
                anchor=repo,
            )
            with self.assertRaises(devcraft_env.DevcraftEnvError) as missing_ctx:
                devcraft_env.optional_path("dataset_root", repo_root=repo)
            self.assertEqual(missing_ctx.exception.code, "BE015")
            doc_missing = devcraft_env.Resolver(repo).doctor(check_git=False)
            self.assertFalse(doc_missing.ok)
            self.assertTrue(
                any(
                    d.resource_id == "dataset_root" and d.status == "BE015"
                    for d in doc_missing.diagnostics
                ),
                msg=doc_missing.diagnostics,
            )

            # repo_main defaults --repo-root to the bound repo root.
            self.assertEqual(
                devcraft_env.repo_main(repo, ["validate-contract", "--no-git"]), 0
            )

            # validate-contract accepts --no-git cleanly.
            val_nogit = subprocess.run(
                [
                    str(REPO_ROOT / "gates" / "check-env.sh"),
                    "validate-contract",
                    "--repo-root",
                    str(repo),
                    "--no-git",
                ],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(val_nogit.returncode, 0, msg=val_nogit.stderr)

            # Invalid .config/devcraft.toml fails check-env.sh non-zero.
            (repo / ".config" / "devcraft.toml").write_text(
                "schema_version = 99\n", encoding="utf-8"
            )
            bad = subprocess.run(
                [str(REPO_ROOT / "gates" / "check-env.sh")],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)

    def test_worker_bind_lifecycle_shadowing_recovery_and_worktree_guard(self) -> None:
        bind_script = (
            REPO_ROOT
            / "skills"
            / "collab"
            / "devcraft-worker-bind"
            / "scripts"
            / "bind_worker.py"
        )
        sample_worker_toml = (
            "schema_version = 1\n"
            'status = "configured"\n\n'
            "[human]\n"
            'language = "zh-CN"\n'
            'code_terms = "en-literal"\n'
            'verbosity = "concise"\n'
            'pushback_style = "direct"\n'
            'custom_rules = ["Always show trade-offs before destructive migrations."]\n\n'
            "[human.autonomy]\n"
            'read_and_test = "auto"\n'
            'code_edits = "auto"\n'
            'destructive_or_git = "confirm"\n\n'
            "[runners.codex_cli]\n"
            'command = "codex"\n'
            'model_family = "openai"\n'
            'read_only_args = ["exec", "--sandbox", "read-only"]\n'
            'counter_bias = "surface silent edge-case regressions"\n\n'
            "[runners.dsh_flash]\n"
            'command = "env"\n'
            'model_family = "deepseek"\n'
            'read_only_args = ["DSH_PERMISSION_MODE=read-only", "dsh", "--profile", "headless"]\n'
            'counter_bias = ""\n\n'
            "[roles]\n"
            'preferred_reviewers = ["codex_cli", "dsh_flash"]\n'
            'preferred_council = ["dsh_flash", "codex_cli"]\n'
            'preferred_workers = ["codex_cli"]\n'
            "max_parallel_workers = 2\n"
            'worktree_root = "~/.cache/devcraft/worktrees"\n'
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_home = tmp_path / "home"
            fake_home.mkdir()
            cfg_dir = fake_home / ".config" / "devcraft"
            codex_dir = fake_home / ".codex"
            codex_dir.mkdir(parents=True)
            dsh_dir = fake_home / ".dsh-custom"
            dsh_dir.mkdir(parents=True)
            claude_dir = fake_home / ".claude"
            claude_dir.mkdir(parents=True)
            neutral_cwd = tmp_path / "scratch-cwd"
            neutral_cwd.mkdir()

            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["DEVCRAFT_CONFIG"] = str(cfg_dir)
            env["CODEX_HOME"] = str(codex_dir)
            env["DSH_HOME"] = str(dsh_dir)

            # 1. Initial probe reports missing and unshadowed.
            p1 = subprocess.run(
                [sys.executable, str(bind_script), "probe", "--json"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            info1 = json.loads(p1.stdout)
            self.assertEqual(info1["status"], "missing")
            self.assertFalse(info1["codex_shadowed_by_override"])
            self.assertIn("dsh", info1["available_clis"])
            self.assertIn("agy", info1["available_clis"])
            self.assertEqual(info1["client_targets"]["dsh"], str(dsh_dir / "AGENTS.md"))

            # Whitespace-only DSH_HOME must fall back cleanly to ~/.dsh/AGENTS.md.
            ws_env = dict(env)
            ws_env["DSH_HOME"] = "   "
            p_ws = subprocess.run(
                [sys.executable, str(bind_script), "probe", "--json"],
                cwd=neutral_cwd,
                env=ws_env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(
                json.loads(p_ws.stdout)["client_targets"]["dsh"],
                str(fake_home / ".dsh" / "AGENTS.md"),
            )

            # Non-string autonomy value must fail cleanly with BindError (no TypeError traceback).
            bad_auto = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--stdin"],
                input='schema_version = 1\nstatus = "configured"\n[human.autonomy]\nread_and_test = ["auto"]\n',
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad_auto.returncode, 1)
            self.assertIn("human.autonomy.read_and_test", bad_auto.stderr)
            self.assertNotIn("Traceback", bad_auto.stderr)

            # 2. Non-empty AGENTS.override.md triggers shadowing detection and apply stderr warning.
            (codex_dir / "AGENTS.override.md").write_text(
                "# Override active\n", encoding="utf-8"
            )
            p2 = subprocess.run(
                [sys.executable, str(bind_script), "probe", "--json"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertTrue(json.loads(p2.stdout)["codex_shadowed_by_override"])

            claude_md = claude_dir / "CLAUDE.md"
            codex_md = codex_dir / "AGENTS.md"
            dsh_md = dsh_dir / "AGENTS.md"
            claude_orig = "# Personal Claude Header\n\nKeep this paragraph intact.\n"
            codex_orig = "# Personal Codex Header\n"
            dsh_orig = "# Personal DSH Header\n"
            claude_md.write_text(claude_orig, encoding="utf-8")
            codex_md.write_text(codex_orig, encoding="utf-8")
            dsh_md.write_text(dsh_orig, encoding="utf-8")

            app = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                    "--target",
                    str(codex_md),
                    "--target",
                    str(dsh_md),
                ],
                input=sample_worker_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(app.returncode, 0, msg=app.stderr)
            self.assertIn("AGENTS.override.md", app.stderr)

            profile_path = cfg_dir / "worker.toml"
            self.assertTrue(profile_path.is_file())
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(profile_path.stat().st_mode), 0o600)

            claude_after = claude_md.read_text(encoding="utf-8")
            dsh_after = dsh_md.read_text(encoding="utf-8")
            self.assertIn("# Personal DSH Header\n", dsh_after)
            self.assertIn("<!-- begin:devcraft-human -->", dsh_after)
            bound_doc = tomllib.loads(profile_path.read_text(encoding="utf-8"))
            self.assertIn(str(dsh_md), bound_doc["human"]["managed_targets"])
            self.assertIn(
                "# Personal Claude Header\n\nKeep this paragraph intact.", claude_after
            )
            self.assertIn("<!-- begin:devcraft-human -->", claude_after)
            self.assertIn(
                "begins on line 1 with `[DEVCRAFT-RELAY-ENVELOPE]`", claude_after
            )
            self.assertIn(
                "web-search (verify/adapt) on discussion/design entry by system date",
                claude_after,
            )
            self.assertIn(
                "hide routine execution/passing-check noise, expose falsified hypotheses (with bounds) & decision seams",
                claude_after,
            )
            self.assertIn("unrequested did-not-touch lists", claude_after)
            self.assertIn(
                "${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/{expression-invariants,human-reporting}.md",
                claude_after,
            )
            block_match = re.search(
                r"<!-- begin:devcraft-human -->.*<!-- end:devcraft-human -->",
                claude_after,
                flags=re.DOTALL,
            )
            self.assertIsNotNone(block_match)
            assert block_match is not None
            self.assertLessEqual(len(block_match.group(0).splitlines()), 15)
            # Guard against single-line inline bloat creeping into the default base block.
            base_lines = [
                line
                for line in block_match.group(0).splitlines()
                if not line.startswith("- Personal rule:")
            ]
            self.assertEqual(len(base_lines), 6)
            self.assertLessEqual(len("\n".join(base_lines)), 1100)

            # 3. Clean unbind --purge-profile restores original user prose without markers.
            unb = subprocess.run(
                [sys.executable, str(bind_script), "unbind", "--purge-profile"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(unb.returncode, 0, msg=unb.stderr)
            self.assertFalse(profile_path.exists())
            self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
            self.assertEqual(codex_md.read_text(encoding="utf-8"), codex_orig)
            self.assertEqual(dsh_md.read_text(encoding="utf-8"), dsh_orig)

            # 4a. Pre-flight validation: symlink second target aborts BEFORE touching first target.
            bad_symlink = tmp_path / "symlink-target.md"
            bad_symlink.symlink_to(codex_md)
            preflight_fail = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                    "--target",
                    str(bad_symlink),
                ],
                input=sample_worker_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(preflight_fail.returncode, 0)
            self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
            self.assertEqual(codex_md.read_text(encoding="utf-8"), codex_orig)
            self.assertEqual(dsh_md.read_text(encoding="utf-8"), dsh_orig)

            # 4b. Mid-batch write failure recovery: second target in unwritable dir fails after
            # mutating first target, yet worker.toml tracks first target so plain `unbind` cleans up.
            if os.name == "posix" and os.geteuid() != 0:
                ro_dir = tmp_path / "readonly-client"
                ro_dir.mkdir()
                ro_target = ro_dir / "GEMINI.md"
                ro_dir.chmod(0o555)
                try:
                    partial = subprocess.run(
                        [
                            sys.executable,
                            str(bind_script),
                            "apply",
                            "--stdin",
                            "--target",
                            str(claude_md),
                            "--target",
                            str(ro_target),
                        ],
                        input=sample_worker_toml,
                        cwd=neutral_cwd,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(partial.returncode, 0)
                    self.assertIn(
                        "<!-- begin:devcraft-human -->",
                        claude_md.read_text(encoding="utf-8"),
                    )
                    recover = subprocess.run(
                        [sys.executable, str(bind_script), "unbind"],
                        cwd=neutral_cwd,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(recover.returncode, 0, msg=recover.stderr)
                    self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
                finally:
                    ro_dir.chmod(0o755)

            # 5. --disable writes disabled tombstone and strips active managed blocks.
            app2 = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                ],
                input=sample_worker_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(app2.returncode, 0)
            dis = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--disable"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dis.returncode, 0, msg=dis.stderr)
            self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
            disabled_doc = tomllib.loads(profile_path.read_text(encoding="utf-8"))
            self.assertEqual(disabled_doc["status"], "disabled")
            self.assertEqual(disabled_doc["human"]["managed_targets"], [])

            # 6. Refuses touching targets inside a git worktree even when run from a neutral CWD.
            worktree_repo = tmp_path / "active-repo"
            worktree_repo.mkdir()
            _git(worktree_repo, "init", "-b", "main")
            repo_agents = worktree_repo / "AGENTS.md"
            repo_agents.write_text("# Repo contract\n", encoding="utf-8")
            for run_cwd in (worktree_repo, neutral_cwd):
                refuse_target = subprocess.run(
                    [
                        sys.executable,
                        str(bind_script),
                        "apply",
                        "--stdin",
                        "--target",
                        str(repo_agents),
                    ],
                    input=sample_worker_toml,
                    cwd=run_cwd,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(refuse_target.returncode, 0)
            refuse_unbind = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "unbind",
                    "--target",
                    str(repo_agents),
                ],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(refuse_unbind.returncode, 0)
            self.assertEqual(
                repo_agents.read_text(encoding="utf-8"), "# Repo contract\n"
            )

            # 7. Relative --target is canonicalized to absolute so unbind from another CWD works.
            rel_res = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    "CLAUDE.md",
                ],
                input=sample_worker_toml,
                cwd=claude_dir,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(rel_res.returncode, 0, msg=rel_res.stderr)
            stored_targets = tomllib.loads(profile_path.read_text(encoding="utf-8"))[
                "human"
            ]["managed_targets"]
            self.assertEqual(stored_targets, [str(claude_md)])
            unb_elsewhere = subprocess.run(
                [sys.executable, str(bind_script), "unbind"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(unb_elsewhere.returncode, 0, msg=unb_elsewhere.stderr)
            self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)

            # 8. Inline marker documentation and extra trailing blank lines survive bind/unbind.
            inline_doc = (
                "# Docs\n"
                "Mention `<!-- begin:devcraft-human -->` and `<!-- end:devcraft-human -->` inline.\n\n\n"
            )
            claude_md.write_text(inline_doc, encoding="utf-8")
            inline_apply = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                ],
                input=sample_worker_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(inline_apply.returncode, 0, msg=inline_apply.stderr)
            inline_unbind = subprocess.run(
                [sys.executable, str(bind_script), "unbind"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(inline_unbind.returncode, 0, msg=inline_unbind.stderr)
            self.assertEqual(claude_md.read_text(encoding="utf-8"), inline_doc)
            claude_md.write_text(claude_orig, encoding="utf-8")

            # 9. Role list rejects bare strings & unknown runners; dotted runner IDs round-trip.
            bad_role_str = sample_worker_toml.replace(
                'preferred_reviewers = ["codex_cli", "dsh_flash"]',
                'preferred_reviewers = "codex_cli"',
            )
            res_bad_str = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--stdin"],
                input=bad_role_str,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_bad_str.returncode, 0)

            dotted_toml = (
                'schema_version = 1\nstatus = "configured"\n\n'
                '[runners."codex.astra"]\ncommand = "codex"\nmodel_family = "openai"\n\n'
                '[roles]\npreferred_reviewers = ["codex.astra"]\n'
            )
            res_dotted = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--stdin"],
                input=dotted_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_dotted.returncode, 0, msg=res_dotted.stderr)
            reloaded_dotted = tomllib.loads(profile_path.read_text(encoding="utf-8"))
            self.assertIn("codex.astra", reloaded_dotted["runners"])

            # 10. Corrupted worker.toml fails closed on --disable / bare unbind, allows explicit recovery.
            rebind = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                ],
                input=sample_worker_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(rebind.returncode, 0, msg=rebind.stderr)
            profile_path.write_text("schema_version = 999\n", encoding="utf-8")
            dis_fail = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--disable"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(dis_fail.returncode, 0)
            self.assertEqual(
                profile_path.read_text(encoding="utf-8"), "schema_version = 999\n"
            )
            bare_unb_fail = subprocess.run(
                [sys.executable, str(bind_script), "unbind"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bare_unb_fail.returncode, 0)
            explicit_recover = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "unbind",
                    "--target",
                    str(claude_md),
                    "--purge-profile",
                ],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                explicit_recover.returncode, 0, msg=explicit_recover.stderr
            )
            self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
            self.assertFalse(profile_path.exists())

            # 11. Exceeding recommended custom_rules (>5) and managed block lines (>15) warns instead of rejecting.
            many_rules = ", ".join(
                f'"Rule {i}: keep output crisp."' for i in range(1, 11)
            )
            many_rules_toml = sample_worker_toml.replace(
                'custom_rules = ["Always show trade-offs before destructive migrations."]',
                f"custom_rules = [{many_rules}]",
            )
            res_many = subprocess.run(
                [
                    sys.executable,
                    str(bind_script),
                    "apply",
                    "--stdin",
                    "--target",
                    str(claude_md),
                ],
                input=many_rules_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_many.returncode, 0, msg=res_many.stderr)
            self.assertIn("warning: human.custom_rules has 10 rules", res_many.stderr)
            self.assertIn(
                "warning: rendered managed block is 16 lines", res_many.stderr
            )
            probe_many = subprocess.run(
                [sys.executable, str(bind_script), "probe", "--json"],
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(probe_many.stdout)["status"], "configured")
            self.assertIn(
                "Rule 10: keep output crisp.", claude_md.read_text(encoding="utf-8")
            )

            # 12. max_parallel_workers allows arbitrary positive integers (>= 1) and rejects < 1.
            hundred_workers_toml = sample_worker_toml.replace(
                "max_parallel_workers = 2", "max_parallel_workers = 100"
            )
            res_hundred = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--stdin"],
                input=hundred_workers_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_hundred.returncode, 0, msg=res_hundred.stderr)
            zero_workers_toml = sample_worker_toml.replace(
                "max_parallel_workers = 2", "max_parallel_workers = 0"
            )
            res_zero = subprocess.run(
                [sys.executable, str(bind_script), "apply", "--stdin"],
                input=zero_workers_toml,
                cwd=neutral_cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_zero.returncode, 0)
            for bad_val in ("true", '"auto"'):
                bad_workers_toml = sample_worker_toml.replace(
                    "max_parallel_workers = 2", f"max_parallel_workers = {bad_val}"
                )
                res_bad = subprocess.run(
                    [sys.executable, str(bind_script), "apply", "--stdin"],
                    input=bad_workers_toml,
                    cwd=neutral_cwd,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    res_bad.returncode,
                    0,
                    msg=f"max_parallel_workers={bad_val} should fail",
                )
            self.assertIn("positive integer (>= 1)", res_zero.stderr)

    def test_relay_dispatch_helper_autonomy_adapters_and_audit(self) -> None:
        dispatch_script = (
            REPO_ROOT
            / "skills"
            / "collab"
            / "relay-dispatch"
            / "scripts"
            / "dispatch_worker.py"
        )
        self.assertTrue(dispatch_script.is_file())

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            (repo / "src").mkdir()
            (repo / "src" / "leaf.py").write_text("x = 1\n", encoding="utf-8")
            (repo / "src" / "other.py").write_text("y = 2\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")
            base_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()

            wt_root = tmp_path / "worktrees"
            cfg_confirm = tmp_path / "worker_confirm.toml"
            cfg_confirm.write_text(
                "schema_version = 1\n"
                'status = "configured"\n\n'
                "[human]\n"
                'language = "en"\n\n'
                "[human.autonomy]\n"
                'read_and_test = "auto"\n'
                'code_edits = "confirm"\n'
                'destructive_or_git = "confirm"\n\n'
                "[runners.dsh_flash]\n"
                'command = "env"\n'
                'model_family = "deepseek"\n'
                'read_only_args = ["DSH_PERMISSION_MODE=read-only", "dsh", "--profile", "headless"]\n\n'
                "[runners.codex_cli]\n"
                'command = "codex"\n'
                'model_family = "openai"\n'
                'read_only_args = ["exec", "--ephemeral", "-s", "read-only", "-m", "gpt-6.3-astra"]\n\n'
                "[runners.unknown_tool]\n"
                'command = "mystery"\n'
                'model_family = "other_x"\n'
                'read_only_args = ["--ro"]\n\n'
                "[roles]\n"
                'preferred_workers = ["dsh_flash", "codex_cli"]\n'
                "max_parallel_workers = 16\n"
                f'worktree_root = "{wt_root}"\n',
                encoding="utf-8",
            )
            prompt_file = tmp_path / "prompt.txt"
            prompt_file.write_text("edit leaf.py\n", encoding="utf-8")

            # 1. Refuses worktree creation when destructive_or_git='confirm' without --confirm-git
            res_no_git = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_confirm),
                    "prepare",
                    "--repo",
                    str(repo),
                    "--name",
                    "wt1",
                    "--allow",
                    "src/leaf.py",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_no_git.returncode, 0)
            self.assertIn("destructive_or_git", res_no_git.stderr)

            # 2. Rejects malicious allowlist paths (traversal, abs, .git, nested .git, glob)
            for bad_allow in (
                "../escape.py",
                "/etc/passwd",
                ".git/config",
                "sub/.git/config",
                "a/b/.git",
                "src/*.py",
            ):
                res_bad_path = subprocess.run(
                    [
                        sys.executable,
                        str(dispatch_script),
                        "--config",
                        str(cfg_confirm),
                        "prepare",
                        "--repo",
                        str(repo),
                        "--name",
                        "wt_bad",
                        "--allow",
                        bad_allow,
                        "--confirm-git",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    res_bad_path.returncode,
                    0,
                    msg=f"bad allow path accepted: {bad_allow}",
                )

            # 3. Provision clean detached worktree with --confirm-git
            res_prep = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_confirm),
                    "prepare",
                    "--repo",
                    str(repo),
                    "--name",
                    "wt1",
                    "--allow",
                    "src/leaf.py",
                    "--confirm-git",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            wt_path = Path(json.loads(res_prep.stdout)["worktree"])
            self.assertTrue(wt_path.is_dir())

            # 4. Refuses write run when code_edits='confirm' without --allow-edit
            res_no_edit = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_confirm),
                    "run",
                    "--worktree",
                    str(wt_path),
                    "--prompt-file",
                    str(prompt_file),
                    "--allow",
                    "src/leaf.py",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_no_edit.returncode, 0)
            self.assertIn("code_edits", res_no_edit.stderr)

            # 5. Unknown runner fails closed even with --allow-edit
            res_unknown = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_confirm),
                    "run",
                    "--worktree",
                    str(wt_path),
                    "--runner",
                    "unknown_tool",
                    "--prompt-file",
                    str(prompt_file),
                    "--allow",
                    "src/leaf.py",
                    "--allow-edit",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_unknown.returncode, 0)
            self.assertIn("unsupported runner", res_unknown.stderr)

            # 6. Audit passes on clean allowlist edit & exports patch
            (wt_path / "src" / "leaf.py").write_text("x = 42\n", encoding="utf-8")
            patch_out = tmp_path / "leaf.patch"
            res_ok = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "audit",
                    "--worktree",
                    str(wt_path),
                    "--base-sha",
                    base_sha,
                    "--allow",
                    "src/leaf.py",
                    "--patch-out",
                    str(patch_out),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            aud_ok = json.loads(res_ok.stdout)
            self.assertTrue(aud_ok["clean"])
            self.assertTrue(patch_out.is_file())
            self.assertIn("x = 42", patch_out.read_text(encoding="utf-8"))

            # 7. Audit rejects out-of-allowlist edits and symlinks
            (wt_path / "src" / "other.py").write_text("y = 99\n", encoding="utf-8")
            (wt_path / "src" / "sneaky_link").symlink_to(tmp_path / "prompt.txt")
            res_dirty = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "audit",
                    "--worktree",
                    str(wt_path),
                    "--base-sha",
                    base_sha,
                    "--allow",
                    "src/leaf.py",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_dirty.returncode, 1)
            aud_dirty = json.loads(res_dirty.stdout)
            self.assertFalse(aud_dirty["clean"])
            self.assertTrue(
                any("out_of_allowlist" in v for v in aud_dirty["violations"])
            )
            self.assertTrue(
                any("forbidden_symlink" in v for v in aud_dirty["violations"])
            )

            # 8. Audit rejects unauthorized HEAD drift (git commit inside worker)
            (wt_path / "src" / "sneaky_link").unlink()
            _git(wt_path, "checkout", "--", "src/other.py")
            _git(wt_path, "add", "src/leaf.py")
            _git(wt_path, "commit", "-m", "unauthorized")
            res_drift = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "audit",
                    "--worktree",
                    str(wt_path),
                    "--base-sha",
                    base_sha,
                    "--allow",
                    "src/leaf.py",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_drift.returncode, 1)
            self.assertTrue(
                any(
                    "head_drift" in v
                    for v in json.loads(res_drift.stdout)["violations"]
                )
            )

            # 9. Cleanup with --force --confirm-git removes worktree cleanly
            res_cln = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_confirm),
                    "cleanup",
                    "--repo",
                    str(repo),
                    "--worktree",
                    str(wt_path),
                    "--force",
                    "--confirm-git",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(res_cln.stdout)["status"], "REMOVED")
            self.assertFalse(wt_path.exists())

    def test_relay_dispatch_env_unwrapping_hardening_and_orphan_guard(self) -> None:
        import importlib.util

        dispatch_script = (
            REPO_ROOT
            / "skills"
            / "collab"
            / "relay-dispatch"
            / "scripts"
            / "dispatch_worker.py"
        )
        spec = importlib.util.spec_from_file_location(
            "dispatch_worker", dispatch_script
        )
        assert spec is not None and spec.loader is not None
        dw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dw)

        # 1. env-wrapped codex with proxy vars + -m + -c model_reasoning_effort succeeds
        kind, cmd, env = dw.build_trusted_write_adapter(
            "codex_astra",
            {
                "command": "env",
                "read_only_args": [
                    "http_proxy=http://127.0.0.1:7890",
                    "HTTPS_PROXY=http://127.0.0.1:7890",
                    "no_proxy=localhost,127.0.0.1",
                    "codex",
                    "exec",
                    "--ephemeral",
                    "-s",
                    "read-only",
                    "-m",
                    "gpt-6.3-astra",
                    "-c",
                    'model_reasoning_effort="high"',
                ],
            },
            prompt="-leading-dash-prompt",
        )
        self.assertEqual(kind, "codex")
        self.assertEqual(env["http_proxy"], "http://127.0.0.1:7890")
        self.assertEqual(env["HTTPS_PROXY"], "http://127.0.0.1:7890")
        self.assertEqual(env["no_proxy"], "localhost,127.0.0.1")
        self.assertIn("-m", cmd)
        self.assertIn("gpt-6.3-astra", cmd)
        self.assertIn('model_reasoning_effort="high"', cmd)
        self.assertEqual(cmd[-2:], ["--", "-leading-dash-prompt"])
        self.assertEqual(
            dw._parse_codex_config_override('model_reasoning_effort="max"'),
            'model_reasoning_effort="max"',
        )
        for tier in ("default", "fast", "flex", "priority"):
            self.assertEqual(
                dw._parse_codex_config_override(f'service_tier="{tier}"'),
                f'service_tier="{tier}"',
            )
            self.assertEqual(
                dw._parse_codex_config_override(f"service_tier={tier}"),
                f'service_tier="{tier}"',
            )
        with self.assertRaises(ValueError):
            dw._parse_codex_config_override("model_reasoning_effort=ultra")
        with self.assertRaises(ValueError):
            dw._parse_codex_config_override("service_tier=turbo")
        with self.assertRaises(ValueError):
            dw._parse_codex_config_override('service_tier=""priority""')
        _, cmd_dual, _ = dw.build_trusted_write_adapter(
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
                    'service_tier="default"',
                ],
            },
            prompt="hello",
        )
        cfg_pairs = [
            (cmd_dual[idx], cmd_dual[idx + 1])
            for idx in range(len(cmd_dual) - 1)
            if cmd_dual[idx] == "-c"
        ]
        self.assertEqual(
            cfg_pairs,
            [
                ("-c", 'model_reasoning_effort="xhigh"'),
                ("-c", 'service_tier="default"'),
            ],
        )
        for dup_args in (
            ["exec", "--config", 'service_tier="fast"', "-c", 'service_tier="default"'],
            [
                "exec",
                "-c",
                'model_reasoning_effort="high"',
                "--config",
                'model_reasoning_effort="max"',
            ],
        ):
            with self.assertRaises(ValueError):
                dw.build_trusted_write_adapter(
                    "codex_dup_cfg",
                    {"command": "codex", "read_only_args": dup_args},
                    prompt="hello",
                )

        # 2. env-wrapped dsh with leading -- and proxy preserves proxy & forces workspace-write
        kind_d, cmd_d, env_d = dw.build_trusted_write_adapter(
            "dsh_flash",
            {
                "command": "/usr/bin/env",
                "read_only_args": [
                    "--",
                    "http_proxy=http://127.0.0.1:7890",
                    "DSH_PERMISSION_MODE=read-only",
                    "dsh",
                    "--profile",
                    "headless",
                ],
            },
            prompt="hello",
        )
        self.assertEqual(kind_d, "dsh")
        self.assertEqual(env_d["http_proxy"], "http://127.0.0.1:7890")
        self.assertEqual(env_d["DSH_PERMISSION_MODE"], "workspace-write")
        self.assertEqual(cmd_d, ["dsh", "--profile", "headless", "--", "hello"])

        # 3. Exhaustive security rejections (fail closed)
        bad_configs = [
            # Disallowed env key (LD_PRELOAD)
            {
                "command": "env",
                "read_only_args": ["LD_PRELOAD=/tmp/x.so", "codex", "exec"],
            },
            # DSH_PERMISSION_MODE on codex
            {
                "command": "env",
                "read_only_args": ["DSH_PERMISSION_MODE=read-only", "codex", "exec"],
            },
            # env flags before executable (-i, -u)
            {"command": "env", "read_only_args": ["-i", "codex", "exec"]},
            # KEY=val -- cmd (rejected by GNU env)
            {
                "command": "env",
                "read_only_args": [
                    "http_proxy=http://127.0.0.1:7890",
                    "--",
                    "codex",
                    "exec",
                ],
            },
            # Nested env
            {"command": "env", "read_only_args": ["env", "codex", "exec"]},
            # Conflicting proxy case variants
            {
                "command": "env",
                "read_only_args": [
                    "http_proxy=http://127.0.0.1:7890",
                    "HTTP_PROXY=http://127.0.0.1:9999",
                    "codex",
                    "exec",
                ],
            },
            # Proxy URL with credentials
            {
                "command": "env",
                "read_only_args": [
                    "http_proxy=http://u:secret@127.0.0.1:7890",
                    "codex",
                    "exec",
                ],
            },
            # Wildcard no_proxy bypass
            {"command": "env", "read_only_args": ["no_proxy=*", "codex", "exec"]},
            # 'dsh' appearing only as -m value on codex (must NOT route to dsh; also unsupported unknown cmd)
            {"command": "env", "read_only_args": ["other", "-m", "dsh"]},
            # Sandbox-escape -c override on codex
            {
                "command": "codex",
                "read_only_args": ["exec", "-c", 'sandbox_mode="danger-full-access"'],
            },
            # Non-headless dsh profile
            {"command": "dsh", "read_only_args": ["--profile", "tui"]},
            # Non-exec codex subcommand
            {"command": "codex", "read_only_args": ["login"]},
            # Empty env value
            {"command": "env", "read_only_args": ["http_proxy=", "codex", "exec"]},
        ]
        for bad_cfg in bad_configs:
            with self.assertRaises(ValueError, msg=f"should reject {bad_cfg}"):
                dw.build_trusted_write_adapter("bad", bad_cfg, prompt="hi")

        # 4. Adapter validation runs BEFORE worktree creation (no orphaned worktree on failure)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")
            wt_root = tmp_path / "wts"
            cfg_file = tmp_path / "worker.toml"
            cfg_file.write_text(
                "schema_version = 1\n"
                'status = "configured"\n\n'
                "[human.autonomy]\n"
                'code_edits = "auto"\n'
                'destructive_or_git = "auto"\n\n'
                "[runners.bad_codex]\n"
                'command = "codex"\n'
                'model_family = "openai"\n'
                'read_only_args = ["exec", "-c", "sandbox_mode=\\"danger-full-access\\""]\n\n'
                "[roles]\n"
                'preferred_workers = ["bad_codex"]\n'
                "max_parallel_workers = 4\n"
                f'worktree_root = "{wt_root}"\n',
                encoding="utf-8",
            )
            prompt_file = tmp_path / "p.txt"
            prompt_file.write_text("do it\n", encoding="utf-8")
            res = subprocess.run(
                [
                    sys.executable,
                    str(dispatch_script),
                    "--config",
                    str(cfg_file),
                    "run",
                    "--create-worktree",
                    "should_not_exist",
                    "--repo",
                    str(repo),
                    "--prompt-file",
                    str(prompt_file),
                    "--allow",
                    "a.py",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse((wt_root / "should_not_exist").exists())

    def test_relay_dispatch_preflight_dsh_outfile_and_timeout_audit(self) -> None:
        import importlib.util
        import io
        from contextlib import redirect_stdout
        from unittest import mock

        dispatch_script = (
            REPO_ROOT
            / "skills"
            / "collab"
            / "relay-dispatch"
            / "scripts"
            / "dispatch_worker.py"
        )
        spec = importlib.util.spec_from_file_location(
            "dispatch_worker", dispatch_script
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            (repo / "leaf.py").write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            wt_root = tmp_path / "worktrees"
            cfg_file = tmp_path / "worker.toml"
            cfg_file.write_text(
                "schema_version = 1\n"
                'status = "configured"\n\n'
                "[human]\n"
                'language = "en"\n\n'
                "[human.autonomy]\n"
                'code_edits = "auto"\n'
                'destructive_or_git = "auto"\n\n'
                "[runners.codex_max]\n"
                'command = "codex"\n'
                'model_family = "openai"\n'
                'read_only_args = ["exec", "--ephemeral", "-s", "read-only", "-c", "model_reasoning_effort=\\"max\\""]\n\n'
                "[runners.dsh_flash]\n"
                'command = "env"\n'
                'model_family = "deepseek"\n'
                'read_only_args = ["DSH_PERMISSION_MODE=read-only", "dsh", "--profile", "headless"]\n\n'
                "[roles]\n"
                'preferred_workers = ["codex_max", "dsh_flash"]\n'
                "max_parallel_workers = 4\n"
                f'worktree_root = "{wt_root}"\n',
                encoding="utf-8",
            )

            # 1. Preflight reports runner-calibrated defaults, planned-lines & verify-seconds warnings.
            pf_buf = io.StringIO()
            with redirect_stdout(pf_buf):
                rc_pf = mod.main(
                    [
                        "--config",
                        str(cfg_file),
                        "preflight",
                        "--repo",
                        str(repo),
                        "--allow",
                        "leaf.py",
                        "--runner",
                        "codex_max",
                        "--planned-lines",
                        "1200",
                        "--verify-seconds",
                        "1500",
                    ]
                )
            self.assertEqual(rc_pf, 0)
            pf_data = json.loads(pf_buf.getvalue())
            self.assertEqual(pf_data["recommended_timeout_s"], 1800)
            self.assertTrue(pf_data["split_recommended"])
            self.assertTrue(
                any("verify_seconds" in w for w in pf_data["warnings"]),
                msg=pf_data["warnings"],
            )

            # Invalid --out-file inside planned worktree aborts BEFORE creating worktree.
            bad_out_res = mod.main(
                [
                    "--config",
                    str(cfg_file),
                    "run",
                    "--create-worktree",
                    "wt_no_orphan",
                    "--repo",
                    str(repo),
                    "--runner",
                    "dsh_flash",
                    "--prompt-file",
                    str(cfg_file),
                    "--allow",
                    "leaf.py",
                    "--out-file",
                    str(wt_root / "wt_no_orphan" / "inside.txt"),
                ]
            )
            self.assertEqual(bad_out_res, 2)
            self.assertFalse((wt_root / "wt_no_orphan").exists())

            # Prepare detached worktree once for normal dsh --out-file + timeout audit tests.
            prep_buf = io.StringIO()
            with redirect_stdout(prep_buf):
                rc_prep = mod.main(
                    [
                        "--config",
                        str(cfg_file),
                        "prepare",
                        "--repo",
                        str(repo),
                        "--name",
                        "wt_timeout",
                        "--allow",
                        "leaf.py",
                    ]
                )
            self.assertEqual(rc_prep, 0)
            wt_path = Path(json.loads(prep_buf.getvalue())["worktree"])
            prompt_file = tmp_path / "prompt.txt"
            prompt_file.write_text("update leaf.py\n", encoding="utf-8")

            # 2. Normal dsh run writes full stdout to --out-file.
            dsh_out = tmp_path / "dsh_report.txt"
            ok_cmd = [
                sys.executable,
                "-c",
                (
                    "from pathlib import Path; "
                    "Path('leaf.py').write_text('x = 2\\n'); "
                    "print('STATUS: OK\\nFULL_DSH_OUTPUT')"
                ),
            ]
            with mock.patch.object(
                mod,
                "build_trusted_write_adapter",
                return_value=("dsh", ok_cmd, {}),
            ):
                ok_buf = io.StringIO()
                with redirect_stdout(ok_buf):
                    rc_ok = mod.main(
                        [
                            "--config",
                            str(cfg_file),
                            "run",
                            "--worktree",
                            str(wt_path),
                            "--runner",
                            "dsh_flash",
                            "--prompt-file",
                            str(prompt_file),
                            "--allow",
                            "leaf.py",
                            "--out-file",
                            str(dsh_out),
                            "--no-isolate-dsh-home",
                        ]
                    )
            self.assertEqual(rc_ok, 0)
            ok_data = json.loads(ok_buf.getvalue())
            self.assertEqual(ok_data["status"], "OK")
            self.assertFalse(ok_data["timed_out"])
            self.assertIn("FULL_DSH_OUTPUT", dsh_out.read_text(encoding="utf-8"))

            # 3. Timed-out worker edits allowlisted file + spawns grandchild -> exit 124,
            #    audit_worktree runs, patch exported, partial stdout segregated, grandchild killed.
            to_out = tmp_path / "timed_out_report.txt"
            patch_out = tmp_path / "timeout.patch"
            gc_pid_file = tmp_path / "gc_dispatch.pid"
            timeout_cmd = [
                sys.executable,
                "-c",
                (
                    "import subprocess, sys, time; from pathlib import Path; "
                    "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
                    f"Path({str(gc_pid_file)!r}).write_text(str(p.pid)); "
                    "Path('leaf.py').write_text('x = 99\\n'); "
                    "sys.stdout.write('PARTIAL_WORKER_LOG\\n'); sys.stdout.flush(); "
                    "time.sleep(10)"
                ),
            ]
            with mock.patch.object(
                mod,
                "build_trusted_write_adapter",
                return_value=("dsh", timeout_cmd, {}),
            ):
                to_buf = io.StringIO()
                with redirect_stdout(to_buf):
                    rc_to = mod.main(
                        [
                            "--config",
                            str(cfg_file),
                            "run",
                            "--worktree",
                            str(wt_path),
                            "--runner",
                            "dsh_flash",
                            "--prompt-file",
                            str(prompt_file),
                            "--allow",
                            "leaf.py",
                            "--out-file",
                            str(to_out),
                            "--patch-out",
                            str(patch_out),
                            "--timeout",
                            "1",
                            "--no-isolate-dsh-home",
                        ]
                    )
            self.assertEqual(rc_to, 124)
            to_data = json.loads(to_buf.getvalue())
            self.assertEqual(to_data["status"], "TIMEOUT")
            self.assertTrue(to_data["timed_out"])
            self.assertFalse(to_data["report_delivered"])
            self.assertGreater(to_data["retained_partial_bytes"], 0)
            self.assertTrue(to_data["audit"]["clean"])
            self.assertIn("leaf.py", to_data["audit"]["touched_files"])
            self.assertTrue(patch_out.is_file())
            self.assertIn("x = 99", patch_out.read_text(encoding="utf-8"))
            self.assertFalse(to_out.exists())
            partial_p = Path(to_data["partial_out_path"])
            self.assertIn("PARTIAL_WORKER_LOG", partial_p.read_text(encoding="utf-8"))
            if os.name == "posix" and gc_pid_file.exists():
                gc_pid = int(gc_pid_file.read_text(encoding="utf-8").strip())
                with self.assertRaises(ProcessLookupError):
                    os.kill(gc_pid, 0)

            # 4. Non-zero worker exit must NOT publish --out-file; saves segregated .partial.
            err_out = tmp_path / "err_report.txt"
            with mock.patch.object(
                mod,
                "build_trusted_write_adapter",
                return_value=(
                    "dsh",
                    [sys.executable, "-c", "print('FAILED_RUN'); raise SystemExit(1)"],
                    {},
                ),
            ):
                err_buf = io.StringIO()
                with redirect_stdout(err_buf):
                    rc_err = mod.main(
                        [
                            "--config",
                            str(cfg_file),
                            "run",
                            "--worktree",
                            str(wt_path),
                            "--runner",
                            "dsh_flash",
                            "--prompt-file",
                            str(prompt_file),
                            "--allow",
                            "leaf.py",
                            "--out-file",
                            str(err_out),
                            "--no-isolate-dsh-home",
                        ]
                    )
            self.assertEqual(rc_err, 1)
            err_data = json.loads(err_buf.getvalue())
            self.assertEqual(err_data["status"], "ERROR")
            self.assertFalse(err_data["report_delivered"])
            self.assertFalse(err_out.exists())
            self.assertIn(
                "FAILED_RUN",
                Path(err_data["partial_out_path"]).read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
