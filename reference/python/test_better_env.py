#!/usr/bin/env python3
"""Conformance and three-way coexistence test suite for better-env."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import better_env

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_DOCS_SCRIPT = REPO_ROOT / "scripts" / "check-docs.sh"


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


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestContractAndDotenv(unittest.TestCase):
    def test_valid_toml_and_json_contract_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            toml_contract = root / "env-contract.toml"
            toml_contract.write_text(
                "schema_version = 1\n\n"
                "[resources.api_key]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "API_KEY"\n\n'
                "[resources.weights]\n"
                'type = "directory"\n'
                "required = true\n"
                "sensitive = false\n"
                'markers = ["config.json"]\n',
                encoding="utf-8",
            )
            parsed_toml = better_env.load_contract(toml_contract)
            toml_contract.unlink()

            json_contract = root / "env-contract.json"
            json_contract.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "resources": {
                            "api_key": {
                                "type": "string",
                                "required": True,
                                "sensitive": True,
                                "consumer_key": "API_KEY",
                            },
                            "weights": {
                                "type": "directory",
                                "required": True,
                                "sensitive": False,
                                "markers": ["config.json"],
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            parsed_json = better_env.load_contract(json_contract)
            self.assertEqual(parsed_toml.resources, parsed_json.resources)

    def test_contract_rejects_bad_schema_markers_and_url_creds(self) -> None:
        cases = [
            ("schema_version = 2\n[resources]\n", "BE001"),
            (
                'schema_version = 1\nextra = "nope"\n[resources]\n',
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nmarkers = ["../escape"]\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nmarkers = ["/abs/path"]\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[resources.m]\ntype = "file"\nrequired = true\n'
                    'sensitive = false\nupstream = "https://user:secret@mirror.internal/m.bin"\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nsymlink_path = ".agents/notes/bad-link"\n'
                ),
                "BE022",
            ),
            (
                (
                    'schema_version = 1\n[resources.k]\ntype = "file"\nrequired = true\n'
                    'sensitive = true\nsymlink_path = "local/secret"\n'
                ),
                "BE022",
            ),
        ]
        for content, expected_code in cases:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "env-contract.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(better_env.BetterEnvError) as ctx:
                    better_env.load_contract(path)
                self.assertEqual(ctx.exception.code, expected_code, msg=content)

    def test_dotenv_data_semantics_and_redacted_parse_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env.local"
            env_file.write_bytes(
                b"\xef\xbb\xbf"
                b"# comment line\r\n"
                b"export SIMPLE=abc=123 # trailing comment\r\n"
                b"SINGLE='keep # and $VAR and \\n literal'\n"
                b'DOUBLE="line1\\n$NO_EXPAND # inside"\n'
                b"DUP=first\n"
                b"DUP=second\n"
                b"EMPTY=\n"
            )
            parsed = better_env.parse_dotenv(env_file)
            self.assertEqual(parsed["SIMPLE"], "abc=123")
            self.assertEqual(parsed["SINGLE"], "keep # and $VAR and \\n literal")
            self.assertEqual(parsed["DOUBLE"], "line1\n$NO_EXPAND # inside")
            self.assertEqual(parsed["DUP"], "second")
            self.assertEqual(parsed["EMPTY"], "")

            # Malformed line with a secret value must report line number only, never the secret.
            bad_file = Path(tmp) / ".env.bad"
            secret = "SUPER_SECRET_TOKEN_987654"
            bad_file.write_text(f'OK=1\nBROKEN="{secret}\n', encoding="utf-8")
            with self.assertRaises(better_env.DotenvParseError) as ctx:
                better_env.parse_dotenv(bad_file)
            self.assertEqual(ctx.exception.code, "BE013")
            self.assertIn("line 2", ctx.exception.message)
            self.assertNotIn(secret, ctx.exception.message)


class TestHeterogeneousResolutionAndProfiles(unittest.TestCase):
    def _create_project(self, root: Path) -> tuple[bytes, str]:
        payload = b"sample-eval-payload\n"
        digest = _sha256_bytes(payload)
        (root / "env-contract.toml").write_text(
            "schema_version = 1\n\n"
            "[resources.openai_key]\n"
            'type = "string"\n'
            'role = "secret"\n'
            "required = true\n"
            "sensitive = true\n"
            'consumer_key = "OPENAI_API_KEY"\n\n'
            "[resources.base_model]\n"
            'type = "directory"\n'
            'role = "model"\n'
            "required = true\n"
            "sensitive = false\n"
            'markers = ["config.json"]\n\n'
            "[resources.eval_file]\n"
            'type = "file"\n'
            'role = "dataset"\n'
            "required = true\n"
            "sensitive = false\n"
            f'sha256 = "{digest}"\n'
            "verify_hash = true\n\n"
            "[resources.optional_note]\n"
            'type = "string"\n'
            "required = false\n"
            "sensitive = false\n",
            encoding="utf-8",
        )
        return payload, digest

    def test_collaborators_alice_bob_and_slurm_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            payload, _ = self._create_project(repo)

            # Shared local assets
            rel_model = repo / "local_models" / "m1"
            rel_model.mkdir(parents=True)
            (rel_model / "config.json").write_text("{}\n", encoding="utf-8")

            mnt_model = tmp_path / "mnt_cluster" / "m1"
            mnt_model.mkdir(parents=True)
            (mnt_model / "config.json").write_text("{}\n", encoding="utf-8")

            eval_path = tmp_path / "data" / "eval.bin"
            eval_path.parent.mkdir(parents=True)
            eval_path.write_bytes(payload)

            # Collaborator A (dotenv + relative path + staging provenance ignored by runtime)
            alice_secret = "sk-alice-dotenv-secret-xyz"
            (repo / ".env.local").write_text(
                f"OPENAI_API_KEY={alice_secret}\n",
                encoding="utf-8",
            )
            alice_profile = repo / ".better-env" / "profiles" / "alice.toml"
            better_env.write_profile_atomic(
                alice_profile,
                "schema_version = 1\n"
                'base_dir = "repo"\n\n'
                "[bindings.openai_key]\n"
                'strategy = "dotenv"\n'
                'file = ".env.local"\n'
                'key = "OPENAI_API_KEY"\n\n'
                "[bindings.base_model]\n"
                'strategy = "local-path"\n'
                'path = "local_models/m1"\n\n'
                "[bindings.eval_file]\n"
                'strategy = "local-path"\n'
                f'path = "{eval_path.as_posix()}"\n\n'
                "[bindings.retired_old_id]\n"
                'strategy = "ambient"\n'
                'var = "UNUSED"\n\n'
                "[staging.base_model]\n"
                'source_kind = "https-mirror"\n'
                'cmd = "echo MUST_NEVER_EXECUTE"\n',
            )
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(alice_profile.stat().st_mode), 0o600)
                self.assertEqual(
                    stat.S_IMODE(alice_profile.parent.stat().st_mode), 0o700
                )

            # Even if a different ambient OPENAI_API_KEY exists, dotenv binding does not shadow.
            alice_resolver = better_env.Resolver(
                repo,
                profile_name="alice",
                env={"OPENAI_API_KEY": "ambient-should-not-shadow"},
            )
            report_a = alice_resolver.doctor(check_git=False)
            self.assertTrue(report_a.ok)
            self.assertEqual(alice_resolver.get_string("openai_key"), alice_secret)
            self.assertEqual(alice_resolver.get_path("base_model"), rel_model)
            self.assertIsNone(alice_resolver.get_string("optional_note"))

            statuses_a = {d.resource_id: d.status for d in report_a.diagnostics}
            self.assertEqual(statuses_a["optional_note"], "OPTIONAL_MISSING")
            self.assertEqual(statuses_a["retired_old_id"], "BE020")

            # Safe JSON output must never leak Alice's secret.
            safe_json = json.dumps(report_a.to_safe_dict())
            self.assertNotIn(alice_secret, safe_json)

            # Collaborator B (ambient + mounted path)
            bob_secret = "sk-bob-global-secret-456"
            bob_profile = repo / ".better-env" / "profiles" / "bob.toml"
            better_env.write_profile_atomic(
                bob_profile,
                "schema_version = 1\n"
                'base_dir = "repo"\n\n'
                "[bindings.openai_key]\n"
                'strategy = "ambient"\n'
                'var = "OPENAI_API_KEY"\n\n'
                "[bindings.base_model]\n"
                'strategy = "local-path"\n'
                f'path = "{mnt_model.as_posix()}"\n\n'
                "[bindings.eval_file]\n"
                'strategy = "local-path"\n'
                f'path = "{eval_path.as_posix()}"\n',
            )
            bob_ok = better_env.Resolver(
                repo,
                profile_name="bob",
                env={"OPENAI_API_KEY": bob_secret},
            )
            self.assertTrue(bob_ok.doctor(check_git=False).ok)
            self.assertEqual(bob_ok.get_string("openai_key"), bob_secret)

            # Simulate SLURM sbatch --export=NONE stripping ambient variable on compute node.
            bob_slurm_stripped = better_env.Resolver(repo, profile_name="bob", env={})
            slurm_report = bob_slurm_stripped.doctor(check_git=False)
            self.assertFalse(slurm_report.ok)
            statuses_slurm = {d.resource_id: d.status for d in slurm_report.diagnostics}
            self.assertEqual(statuses_slurm["openai_key"], "BE011")

    def test_broken_symlink_missing_marker_hash_mismatch_and_symlink_write_guard(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            self._create_project(repo)

            broken_link = tmp_path / "dangling_model"
            broken_link.symlink_to(tmp_path / "does_not_exist")

            wrong_file = tmp_path / "wrong_eval.bin"
            wrong_file.write_bytes(b"corrupted-bytes")

            profile = repo / ".better-env" / "profiles" / "default.toml"
            better_env.write_profile_atomic(
                profile,
                "schema_version = 1\n"
                '[bindings.openai_key]\nstrategy = "ambient"\nvar = "K"\n'
                f'[bindings.base_model]\nstrategy = "local-path"\npath = "{broken_link.as_posix()}"\n'
                f'[bindings.eval_file]\nstrategy = "local-path"\npath = "{wrong_file.as_posix()}"\n',
            )
            rep = better_env.Resolver(repo, env={"K": "val"}).doctor(check_git=False)
            self.assertFalse(rep.ok)
            statuses = {d.resource_id: d.status for d in rep.diagnostics}
            self.assertEqual(statuses["base_model"], "BE016")
            self.assertEqual(statuses["eval_file"], "BE019")

            # Refuse overwriting a symlinked profile destination.
            sym_profile = repo / ".better-env" / "profiles" / "sym.toml"
            sym_profile.symlink_to(tmp_path / "target.toml")
            with self.assertRaises(better_env.BetterEnvError) as ctx:
                better_env.write_profile_atomic(sym_profile, "schema_version = 1\n")
            self.assertEqual(ctx.exception.code, "BE002")


class TestThreeWayCoexistenceFixtures(unittest.TestCase):
    def _write_i18n_pair(self, md_path: Path, en_text: str, zh_text: str) -> None:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(en_text, encoding="utf-8")
        zh_path = md_path.with_suffix(".zh.md")
        zh_path.write_text(zh_text, encoding="utf-8")
        digest = _sha256_bytes(md_path.read_bytes())
        i18n_path = md_path.with_suffix(".i18n.yaml")
        i18n_path.write_text(f"source_sha256: {digest}\n", encoding="utf-8")

    def test_coexistence_with_better_docs_i18n_budget_submodule_and_codebase_ignores(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Create a real local child repo for closed-submodule testing.
            sub_origin = tmp_path / "sub_origin"
            sub_origin.mkdir()
            _git(sub_origin, "init", "-b", "main")
            (sub_origin / "README.md").write_text(
                "# External Submodule\n", encoding="utf-8"
            )
            _git(sub_origin, "add", "README.md")
            _git(sub_origin, "commit", "-m", "init sub")

            repo = tmp_path / "target_repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")

            # 1. Install better-codebase floor (.env* + !.env.example + .agents/scratch/)
            #    and better-env ignore (.better-env/).
            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.env\n.env.*\n!.env.example\n.better-env/\n",
                encoding="utf-8",
            )
            (repo / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")

            # 2. Install better-docs with i18n-en-zh, tight AGENTS.md budget, notes, archive seal.
            (repo / "scripts").mkdir()
            shutil.copy2(CHECK_DOCS_SCRIPT, repo / "scripts" / "check-docs.sh")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\n"
                "Follow [docs/AGENTS.md](docs/AGENTS.md) for docs and "
                "[env-contract.toml](env-contract.toml) for local resources.\n"
                "Local bindings stay in `.better-env/` and `.env.local`.\n",
                encoding="utf-8",
            )
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            self._write_i18n_pair(
                repo / "docs" / "AGENTS.md",
                "# Documentation Standard\n\nKeep canonical facts in one tier.\n",
                "# 文档规范\n\n每项事实只保留一个权威位置。\n",
            )
            self._write_i18n_pair(
                repo / "README.md",
                "# Target Repo\n\nDemo project combining all three kits.\n",
                "# 目标仓库\n\n组合三个工具包的示例项目。\n",
            )
            (repo / ".agents" / "notes" / "archived").mkdir(parents=True)
            (repo / ".agents" / "notes" / "archived" / "AGENTS.md").write_text(
                "# Archived\n\nFrozen notes.\n",
                encoding="utf-8",
            )
            (repo / ".agents" / "notes" / "archived" / "manifest.sha256").write_text(
                "",
                encoding="utf-8",
            )

            # Brownfield env migration proposed note with required BD030-BD032 + BD060 companions.
            note_en = (
                "# Agent Note: Migrate local paths to env-contract\n\n"
                "Status: proposed\n\n"
                "## Problem\n\nScattered local paths break collaborator runs.\n\n"
                "## Proposal\n\nAdopt `env-contract.toml` with one owning module.\n\n"
                "## Alternatives considered\n\nSingle shared `.env` file.\n\n"
                "## Acceptance criteria\n\nDoctor exits 0 on all profiles.\n\n"
                "## Risks\n\nMissing mounts on compute nodes.\n"
            )
            note_zh = (
                "# Agent Note: 迁移本地路径至 env-contract\n\n"
                "Status: proposed\n\n"
                "## Problem\n\n分散的本地路径导致协作运行失败。\n\n"
                "## Proposal\n\n采用 `env-contract.toml` 与单一归属模块。\n\n"
                "## Alternatives considered\n\n单一共享 `.env` 文件。\n\n"
                "## Acceptance criteria\n\n所有配置文件通过 doctor 检查。\n\n"
                "## Risks\n\n计算节点缺少挂载目录。\n"
            )
            self._write_i18n_pair(
                repo
                / ".agents"
                / "notes"
                / "proposed"
                / "process"
                / "2026-11-27-env-migration.md",
                note_en,
                note_zh,
            )

            # Opt-in verbatim vendored steady-state skills (exempt from BD060, checked by BD020/BD050).
            for skill_name in ("env-bind", "env-doctor"):
                shutil.copytree(
                    REPO_ROOT / "skills" / skill_name,
                    repo / ".agents" / "skills" / skill_name,
                )

            # Add closed submodule.
            _git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(sub_origin),
                "external/dep",
            )

            (repo / "docs-check.conf").write_text(
                "kit_version=0.1.0\n"
                "language_mode=i18n-en-zh\n"
                "language_primary=en\n"
                "feature_notes=true\n"
                "feature_archive_seal=true\n"
                "feature_budgets=true\n"
                "budget=AGENTS.md:45\n"
                "submodule_external=external/dep\n",
                encoding="utf-8",
            )

            # 3. Install better-env contract + local profile + tracked .env.example.
            (repo / "env-contract.toml").write_text(
                "schema_version = 1\n\n"
                "[resources.openai_key]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "OPENAI_API_KEY"\n',
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "initial 3-way fixture")

            # Verify better-docs check gate exits 0 (BD001-BD070 clean).
            docs_proc = subprocess.run(
                [str(repo / "scripts" / "check-docs.sh")],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                docs_proc.returncode,
                0,
                msg=f"check-docs.sh failed:\nSTDOUT:\n{docs_proc.stdout}\nSTDERR:\n{docs_proc.stderr}",
            )

            # Create local gitignored binding & dotenv; verify tracked .env.example does NOT trigger BE021.
            (repo / ".env.local").write_text(
                "OPENAI_API_KEY=sk-fixture-secret\n", encoding="utf-8"
            )
            better_env.write_profile_atomic(
                repo / ".better-env" / "profiles" / "default.toml",
                "schema_version = 1\n"
                '[bindings.openai_key]\nstrategy = "dotenv"\nfile = ".env.local"\nkey = "OPENAI_API_KEY"\n',
            )
            rep_ok = better_env.Resolver(repo).doctor(check_git=True)
            self.assertTrue(rep_ok.ok, msg=rep_ok.diagnostics)

            # Force-tracking .env.local must immediately fail BE021.
            _git(repo, "add", "-f", ".env.local")
            rep_tracked = better_env.Resolver(repo).doctor(check_git=True)
            self.assertFalse(rep_tracked.ok)
            codes = [d.status for d in rep_tracked.diagnostics]
            self.assertIn("BE021", codes)

    def test_cli_validate_and_doctor_redaction_and_reverse_install_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "reverse_repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")

            # 1. Install better-env first.
            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.better-env/\n.env.local\n",
                encoding="utf-8",
            )
            (repo / "env-contract.toml").write_text(
                "schema_version = 1\n\n"
                "[resources.api_token]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "API_TOKEN"\n',
                encoding="utf-8",
            )
            secret_value = "sk-cli-must-never-appear-777"
            (repo / ".env.local").write_text(
                f"API_TOKEN={secret_value}\n", encoding="utf-8"
            )
            better_env.write_profile_atomic(
                repo / ".better-env" / "profiles" / "default.toml",
                "schema_version = 1\n"
                '[bindings.api_token]\nstrategy = "dotenv"\nfile = ".env.local"\nkey = "API_TOKEN"\n',
            )

            # 2. Install better-docs second, preserving env-contract.toml pointer in AGENTS.md.
            (repo / "scripts").mkdir()
            shutil.copy2(CHECK_DOCS_SCRIPT, repo / "scripts" / "check-docs.sh")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\n"
                "Resource contract: [env-contract.toml](env-contract.toml). "
                "Local profiles live under `.better-env/`.\n"
                "Documentation standard: [docs/AGENTS.md](docs/AGENTS.md).\n",
                encoding="utf-8",
            )
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            (repo / "docs").mkdir()
            (repo / "docs" / "AGENTS.md").write_text(
                "# Documentation Standard\n\nSingle canonical tier per fact.\n",
                encoding="utf-8",
            )
            (repo / "docs-check.conf").write_text(
                "kit_version=0.1.0\n"
                "language_mode=single-en\n"
                "language_primary=en\n"
                "feature_notes=false\n"
                "feature_archive_seal=false\n"
                "feature_budgets=true\n"
                "budget=AGENTS.md:80\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "reverse order fixture")

            # Verify CLI validate-contract, CLI doctor --json, and check-docs.sh all exit 0.
            py_cli = str(REPO_ROOT / "reference" / "python" / "better_env.py")
            val_proc = subprocess.run(
                [sys.executable, py_cli, "validate-contract", "--repo-root", str(repo)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(val_proc.returncode, 0, msg=val_proc.stderr)

            doc_proc = subprocess.run(
                [sys.executable, py_cli, "doctor", "--repo-root", str(repo), "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(doc_proc.returncode, 0, msg=doc_proc.stderr)
            self.assertNotIn(secret_value, doc_proc.stdout)
            self.assertNotIn(secret_value, doc_proc.stderr)
            payload = json.loads(doc_proc.stdout)
            self.assertTrue(payload["ok"])

            docs_proc = subprocess.run(
                [str(repo / "scripts" / "check-docs.sh")],
                cwd=repo,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                docs_proc.returncode,
                0,
                msg=f"check-docs.sh failed:\n{docs_proc.stdout}\n{docs_proc.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
