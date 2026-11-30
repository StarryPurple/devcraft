#!/usr/bin/env python3
"""Cross-kit interoperability, installer, and SDK contract tests for devcraft."""

from __future__ import annotations

import os
import re
import shutil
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

import better_env  # noqa: E402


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
        sdk_version = pyproject["project"]["version"]
        self.assertEqual(sdk_version, better_env.__version__)
        self.assertEqual(pyproject["project"]["requires-python"], ">=3.10")
        self.assertEqual(
            pyproject["project"]["dependencies"],
            ['tomli>=2.0.1; python_version < "3.11"'],
        )

        # Readme referenced by pyproject.toml must exist inside sdks/python/ (no parent traversal).
        readme = pyproject["project"]["readme"]
        self.assertNotIn("..", readme)
        self.assertTrue((REPO_ROOT / "sdks" / "python" / readme).is_file())

        # Language-agnostic root must not have a root pyproject.toml.
        self.assertFalse((REPO_ROOT / "pyproject.toml").exists())

        # Lockstep version matches docs-check.conf kit_version exactly (not prefix match).
        conf_text = (REPO_ROOT / "docs-check.conf").read_text(encoding="utf-8")
        self.assertRegex(conf_text, rf"(?m)^kit_version={re.escape(sdk_version)}$")

    def test_skills_structure_no_parent_traversal_and_frontmatter(self) -> None:
        pillars = ("docs", "codebase", "env", "devcraft")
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
                match = re.search(r"^name:\s*([A-Za-z0-9_-]+)\s*$", text, flags=re.MULTILINE)
                self.assertIsNotNone(match, msg=f"missing frontmatter name in {manifest}")
                assert match is not None
                self.assertEqual(match.group(1), skill_dir.name)
                self.assertNotIn(skill_dir.name, seen_names)
                seen_names.add(skill_dir.name)

                for md_file in skill_dir.rglob("*.md"):
                    content = md_file.read_text(encoding="utf-8")
                    self.assertNotIn(
                        "../",
                        content,
                        msg=f"forbidden parent-climbing relative path in {md_file}",
                    )
        self.assertEqual(len(seen_names), 15)

    def test_install_release_pruning_conflicts_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_home = tmp_path / "home"
            fake_home.mkdir()
            # Copy repo to an ephemeral checkout to verify release links survive checkout removal.
            temp_checkout = tmp_path / "checkout"
            shutil.copytree(
                REPO_ROOT,
                temp_checkout,
                ignore=shutil.ignore_patterns(".git", "__pycache__"),
            )
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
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

            # Remove the temporary checkout; release links must remain valid.
            shutil.rmtree(temp_checkout)
            for target_sub in (".agents/skills", ".claude/skills", ".codex/skills"):
                target_dir = fake_home / target_sub
                self.assertTrue((target_dir / "doc-bootstrap" / "SKILL.md").is_file())
                self.assertTrue((target_dir / "codebase-init" / "SKILL.md").is_file())
                self.assertTrue((target_dir / "env-init" / "SKILL.md").is_file())
                self.assertTrue((target_dir / "devcraft-audit" / "SKILL.md").is_file())
                self.assertTrue((target_dir / "devcraft-reconcile" / "SKILL.md").is_file())
                offboard_ref = (
                    target_dir / "devcraft-reconcile" / "references" / "offboard-checklists.md"
                )
                self.assertTrue(offboard_ref.is_file())
                offboard_text = offboard_ref.read_text(encoding="utf-8")
                for section in (
                    "Offboarding `better-env`",
                    "Offboarding `better-docs`",
                    "Offboarding `better-codebase`",
                    "Full Repository Offboard",
                ):
                    self.assertIn(section, offboard_text)

            proto_dir = fake_home / ".config" / "devcraft" / "protocols"
            self.assertTrue((proto_dir / "collaboration" / "adversarial-review.md").is_file())
            self.assertTrue(
                (fake_home / ".local" / "share" / "devcraft" / "docs" / "tooling-grill.md").is_file()
            )
            # Runtime sync must strip repo-development test suites from DEVCRAFT_HOME.
            runtime_home = fake_home / ".local" / "share" / "devcraft"
            self.assertFalse((runtime_home / "gates" / "conformance").exists())
            self.assertFalse((runtime_home / "gates" / "test-check-bash.sh").exists())
            self.assertFalse((runtime_home / "sdks" / "python" / "tests").exists())
            self.assertTrue((runtime_home / "sdks" / "python" / "src" / "better_env" / "__init__.py").is_file())

            # Re-install with --only docs,devcraft must prune codebase/env links but keep foreign link.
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
            self.assertFalse((agents_skills / "env-init").exists())
            self.assertFalse((agents_skills / "codebase-init").exists())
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
            self.assertEqual((conflict_dir / "marker.txt").read_text(encoding="utf-8"), "keep")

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
            self.assertEqual((unmanaged / "docs" / "keep.md").read_text(encoding="utf-8"), "precious")

            # Uninstall cleans owned links and preserves foreign links + non-symlink conflict_dir.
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
            self.assertFalse(proto_dir.exists())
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
                ["bash", str(REPO_ROOT / "install.sh"), "--mode", "dev", "--only", "devcraft"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue(
                (fake_home / ".local" / "share" / "devcraft" / "docs" / "tooling-grill.md").is_file()
            )

    def test_check_env_script_gate_and_sdk_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "consumer"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.better-env/\n.env.local\n!.env.example\n",
                encoding="utf-8",
            )
            (repo / ".env.example").write_text("SAMPLE=1\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\nDocs: [docs/AGENTS.md](docs/AGENTS.md)\nEnv: [env-contract.toml](env-contract.toml)\n",
                encoding="utf-8",
            )
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            (repo / "docs").mkdir()
            (repo / "docs" / "AGENTS.md").write_text("# Docs\n\nSingle tier.\n", encoding="utf-8")
            (repo / "docs-check.conf").write_text(
                "kit_version=0.1.0\nlanguage_mode=single-en\nlanguage_primary=en\n"
                "feature_notes=false\nfeature_archive_seal=false\nfeature_budgets=true\n"
                "budget=AGENTS.md:80\n",
                encoding="utf-8",
            )
            (repo / "env-contract.toml").write_text(
                "schema_version = 1\n\n"
                "[resources.dataset_root]\n"
                'type = "directory"\n'
                "required = false\n"
                "sensitive = false\n\n"
                "[resources.api_secret]\n"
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

            # Poison CWD with a shadowing better_env.py to prove check-env.sh uses -P safe path.
            (repo / "better_env.py").write_text(
                'raise RuntimeError("consumer CWD must not shadow bundled SDK")\n',
                encoding="utf-8",
            )
            # All three script gates pass on the same consumer repo without copying scripts into it.
            for gate in ("check-docs.sh", "check-bash.sh", "check-env.sh"):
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
            self.assertIsNone(better_env.optional_path("dataset_root", repo_root=repo))
            with self.assertRaises(better_env.BetterEnvError) as ctx:
                better_env.require_path("dataset_root", repo_root=repo)
            self.assertEqual(ctx.exception.code, "BE010")

            # Bound dataset_root resolves cleanly even when an unrelated resource has a broken binding.
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            better_env.write_profile_atomic(
                repo / ".better-env" / "profiles" / "default.toml",
                'schema_version = 1\n'
                f'[bindings.dataset_root]\nstrategy = "local-path"\npath = "{data_dir}"\n'
                f'[bindings.api_secret]\nstrategy = "local-path"\npath = "{data_dir}"\n',
                anchor=repo,
            )
            self.assertEqual(
                better_env.require_path("dataset_root", repo_root=repo),
                data_dir.resolve(),
            )
            self.assertEqual(
                better_env.optional_path("dataset_root", repo_root=repo),
                data_dir.resolve(),
            )

            # gates/check-env.sh resolve prints bound path and refuses sensitive/string resources.
            res_ok = subprocess.run(
                [str(REPO_ROOT / "gates" / "check-env.sh"), "resolve", "dataset_root", "--repo-root", str(repo)],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, msg=res_ok.stderr)
            self.assertEqual(res_ok.stdout.strip(), str(data_dir.resolve()))

            secret_val = "sk-must-never-leak-resolve-999"
            secret_env = dict(os.environ, MY_SECRET=secret_val)
            better_env.write_profile_atomic(
                repo / ".better-env" / "profiles" / "default.toml",
                'schema_version = 1\n'
                f'[bindings.dataset_root]\nstrategy = "local-path"\npath = "{data_dir}"\n'
                '[bindings.api_secret]\nstrategy = "ambient"\nvar = "MY_SECRET"\n',
                anchor=repo,
            )
            res_sec = subprocess.run(
                [str(REPO_ROOT / "gates" / "check-env.sh"), "resolve", "api_secret", "--repo-root", str(repo)],
                cwd=repo,
                env=secret_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_sec.returncode, 0)
            self.assertNotIn(secret_val, res_sec.stdout)
            self.assertNotIn(secret_val, res_sec.stderr)

            # Bound optional path pointing to a missing directory must fail closed with BE015
            # in BOTH single-resource runtime resolution and doctor() (single-resolver parity).
            missing_dir = Path(tmp) / "does-not-exist"
            better_env.write_profile_atomic(
                repo / ".better-env" / "profiles" / "default.toml",
                f'schema_version = 1\n[bindings.dataset_root]\nstrategy = "local-path"\npath = "{missing_dir}"\n',
                anchor=repo,
            )
            with self.assertRaises(better_env.BetterEnvError) as missing_ctx:
                better_env.optional_path("dataset_root", repo_root=repo)
            self.assertEqual(missing_ctx.exception.code, "BE015")
            doc_missing = better_env.Resolver(repo).doctor(check_git=False)
            self.assertFalse(doc_missing.ok)
            self.assertTrue(
                any(
                    d.resource_id == "dataset_root" and d.status == "BE015"
                    for d in doc_missing.diagnostics
                ),
                msg=doc_missing.diagnostics,
            )

            # repo_main defaults --repo-root to the bound repo root.
            self.assertEqual(better_env.repo_main(repo, ["validate-contract", "--no-git"]), 0)

            # validate-contract accepts --no-git cleanly.
            val_nogit = subprocess.run(
                [str(REPO_ROOT / "gates" / "check-env.sh"), "validate-contract", "--repo-root", str(repo), "--no-git"],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(val_nogit.returncode, 0, msg=val_nogit.stderr)

            # Invalid env-contract.toml fails check-env.sh non-zero.
            (repo / "env-contract.toml").write_text(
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


if __name__ == "__main__":
    unittest.main()
