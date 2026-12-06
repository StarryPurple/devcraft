#!/usr/bin/env python3
"""Conformance and pillar coexistence test suite for devcraft-env."""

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
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import devcraft_env

REPO_ROOT = Path(__file__).resolve().parents[3]
CHECK_DOCS_SCRIPT = REPO_ROOT / "gates" / "check-docs.sh"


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
    def test_valid_toml_and_json_contract_parity_plus_no_tomli_json_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_dir = root / ".config"
            cfg_dir.mkdir()
            toml_contract = cfg_dir / "devcraft.toml"
            toml_contract.write_text(
                "schema_version = 1\n\n"
                "[docs]\n"
                'kit_version = "0.2.0"\n\n'
                "[env.resources.api_key]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "API_KEY"\n\n'
                "[env.resources.weights]\n"
                'type = "directory"\n'
                "required = true\n"
                "sensitive = false\n"
                'markers = ["config.json"]\n',
                encoding="utf-8",
            )
            parsed_toml = devcraft_env.load_contract(toml_contract)
            toml_contract.unlink()

            json_contract = cfg_dir / "devcraft.json"
            json_contract.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "env": {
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
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(
                devcraft_env._core,
                "_get_tomllib",
                side_effect=ImportError("no tomli needed for json"),
            ):
                parsed_json = devcraft_env.load_contract(json_contract)
                prof_dir = root / ".devcraft" / "profiles"
                prof_dir.mkdir(parents=True)
                weights_dir = root / "w"
                weights_dir.mkdir()
                (weights_dir / "config.json").write_text("{}\n", encoding="utf-8")
                (prof_dir / "default.json").write_text(
                    json.dumps(
                        {
                            "schema_version": 1,
                            "bindings": {
                                "api_key": {"strategy": "ambient", "var": "K"},
                                "weights": {"strategy": "local-path", "path": "w"},
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                res_json = devcraft_env.Resolver(root, env={"K": "secret"}).doctor(
                    check_git=False
                )
                self.assertTrue(res_json.ok)
            self.assertEqual(parsed_toml.resources, parsed_json.resources)

    def test_contract_rejects_bad_schema_personal_keys_floats_duplicates_and_creds(
        self,
    ) -> None:
        cases = [
            ("schema_version = 2\n[env.resources]\n", "BE001"),
            ("schema_version = 1.0\n[env.resources]\n", "BE001"),
            ("schema_version = true\n[env.resources]\n", "BE001"),
            ('schema_version = 1\nextra = "nope"\n[env.resources]\n', "BE002"),
            (
                'schema_version = 1\n[human]\nlanguage = "zh-CN"\n[env.resources]\n',
                "BE002",
            ),
            (
                'schema_version = 1\n[runners.codex]\ncommand = "codex"\n[env.resources]\n',
                "BE002",
            ),
            (
                "schema_version = 1\n[roles]\nmax_parallel_workers = 2\n[env.resources]\n",
                "BE002",
            ),
            ("schema_version = 1\n[docs]\nkit_version = '0.2.0'\n", "BE002"),
            (
                'schema_version = 1\n[env.resources.m]\ntype = ["directory"]\nrequired = true\nsensitive = false\n',
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[env.resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nmarkers = ["../escape"]\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[env.resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nmarkers = ["/abs/path"]\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[env.resources.m]\ntype = "file"\nrequired = true\n'
                    'sensitive = false\nupstream = "https://user:secret@mirror.internal/m.bin"\n'
                ),
                "BE002",
            ),
            (
                (
                    'schema_version = 1\n[env.resources.m]\ntype = "directory"\nrequired = true\n'
                    'sensitive = false\nsymlink_path = ".agents/notes/bad-link"\n'
                ),
                "BE022",
            ),
            (
                (
                    'schema_version = 1\n[env.resources.k]\ntype = "file"\nrequired = true\n'
                    'sensitive = true\nsymlink_path = "local/secret"\n'
                ),
                "BE022",
            ),
        ]
        for content, expected_code in cases:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "devcraft.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(devcraft_env.DevcraftEnvError) as ctx:
                    devcraft_env.load_contract(path)
                self.assertEqual(ctx.exception.code, expected_code, msg=content)

        # Docs-only contract passes static validate-contract (exit 0) when [env] is omitted.
        with tempfile.TemporaryDirectory() as tmp:
            docs_only_repo = Path(tmp) / "docs_only"
            (docs_only_repo / ".config").mkdir(parents=True)
            (docs_only_repo / ".config" / "devcraft.toml").write_text(
                'schema_version = 1\n[docs]\nkit_version = "0.2.0"\n',
                encoding="utf-8",
            )
            self.assertEqual(
                devcraft_env.main(
                    ["validate-contract", "--repo-root", str(docs_only_repo)]
                ),
                0,
            )

        # Duplicate JSON keys must fail BE002 cleanly.
        with tempfile.TemporaryDirectory() as tmp:
            dup_json = Path(tmp) / "devcraft.json"
            dup_json.write_text(
                '{"schema_version": 1, "env": {"resources": {'
                '"a": {"type": "string", "required": true, "sensitive": false}, '
                '"a": {"type": "string", "required": false, "sensitive": false}}}}',
                encoding="utf-8",
            )
            with self.assertRaises(devcraft_env.DevcraftEnvError) as ctx:
                devcraft_env.load_contract(dup_json)
            self.assertEqual(ctx.exception.code, "BE002")

    def test_dotenv_data_semantics_comment_only_unicode_and_redaction(self) -> None:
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
                b"COMMENT_ONLY=   # not a secret value\n"
                b"HASH_LITERAL=#keepme\n" + "UNICODE_SEP=alpha\u2028beta\n".encode()
            )
            parsed = devcraft_env.parse_dotenv(env_file)
            self.assertEqual(parsed["SIMPLE"], "abc=123")
            self.assertEqual(parsed["SINGLE"], "keep # and $VAR and \\n literal")
            self.assertEqual(parsed["DOUBLE"], "line1\n$NO_EXPAND # inside")
            self.assertEqual(parsed["DUP"], "second")
            self.assertEqual(parsed["EMPTY"], "")
            self.assertEqual(parsed["COMMENT_ONLY"], "")
            self.assertEqual(parsed["HASH_LITERAL"], "#keepme")
            self.assertEqual(parsed["UNICODE_SEP"], "alpha\u2028beta")

            bad_file = Path(tmp) / ".env.bad"
            secret = "SUPER_SECRET_TOKEN_987654"
            bad_file.write_text(f'OK=1\nBROKEN="{secret}\n', encoding="utf-8")
            with self.assertRaises(devcraft_env.DotenvParseError) as ctx:
                devcraft_env.parse_dotenv(bad_file)
            self.assertEqual(ctx.exception.code, "BE013")
            self.assertIn("line 2", ctx.exception.message)
            self.assertNotIn(secret, ctx.exception.message)

            if hasattr(os, "mkfifo"):
                fifo_path = Path(tmp) / ".env.fifo"
                os.mkfifo(fifo_path)
                with self.assertRaises(devcraft_env.DevcraftEnvError) as fifo_ctx:
                    devcraft_env.parse_dotenv(fifo_path)
                self.assertEqual(fifo_ctx.exception.code, "BE012")


class TestHeterogeneousResolutionAndProfiles(unittest.TestCase):
    def _create_project(self, root: Path) -> tuple[bytes, str]:
        payload = b"sample-eval-payload\n"
        digest = _sha256_bytes(payload)
        (root / ".config").mkdir(parents=True, exist_ok=True)
        (root / ".config" / "devcraft.toml").write_text(
            "schema_version = 1\n\n"
            "[env.resources.openai_key]\n"
            'type = "string"\n'
            'role = "secret"\n'
            "required = true\n"
            "sensitive = true\n"
            'consumer_key = "OPENAI_API_KEY"\n\n'
            "[env.resources.base_model]\n"
            'type = "directory"\n'
            'role = "model"\n'
            "required = true\n"
            "sensitive = false\n"
            'markers = ["config.json"]\n\n'
            "[env.resources.eval_file]\n"
            'type = "file"\n'
            'role = "dataset"\n'
            "required = true\n"
            "sensitive = false\n"
            f'sha256 = "{digest}"\n'
            "verify_hash = true\n\n"
            "[env.resources.optional_note]\n"
            'type = "string"\n'
            "required = false\n"
            "sensitive = false\n",
            encoding="utf-8",
        )
        return payload, digest

    def test_collaborators_alice_bob_ambient_paths_and_slurm_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            payload, _ = self._create_project(repo)

            rel_model = repo / "local_models" / "m1"
            rel_model.mkdir(parents=True)
            (rel_model / "config.json").write_text("{}\n", encoding="utf-8")

            mnt_model = tmp_path / "mnt_cluster" / "m1"
            mnt_model.mkdir(parents=True)
            (mnt_model / "config.json").write_text("{}\n", encoding="utf-8")

            eval_path = tmp_path / "data" / "eval.bin"
            eval_path.parent.mkdir(parents=True)
            eval_path.write_bytes(payload)

            alice_secret = "sk-alice-dotenv-secret-xyz"
            (repo / ".env.local").write_text(
                f"OPENAI_API_KEY={alice_secret}\nEVAL_PATH={eval_path.as_posix()}\n",
                encoding="utf-8",
            )
            alice_profile = repo / ".devcraft" / "profiles" / "alice.toml"
            devcraft_env.write_profile_atomic(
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
                'strategy = "dotenv"\n'
                'file = ".env.local"\n'
                'key = "EVAL_PATH"\n\n'
                "[bindings.retired_old_id]\n"
                'strategy = "ambient"\n'
                'var = "UNUSED"\n\n'
                "[staging.base_model]\n"
                'source_kind = "https-mirror"\n'
                'cmd = "echo MUST_NEVER_EXECUTE"\n',
                anchor=repo,
            )
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(alice_profile.stat().st_mode), 0o600)
                self.assertEqual(
                    stat.S_IMODE(alice_profile.parent.stat().st_mode), 0o700
                )

            with mock.patch.object(subprocess, "run") as mock_run:
                alice_resolver = devcraft_env.Resolver(
                    repo,
                    profile_name="alice",
                    env={
                        "OPENAI_API_KEY": "ambient-should-not-shadow",
                        "DEVCRAFT_ENV_PROFILE_FILE": str(
                            tmp_path / "wrong-profile.toml"
                        ),
                    },
                )
                report_a = alice_resolver.doctor(check_git=False)
                self.assertTrue(report_a.ok)
                self.assertEqual(alice_resolver.get_string("openai_key"), alice_secret)
                self.assertEqual(alice_resolver.get_path("base_model"), rel_model)
                self.assertEqual(alice_resolver.get_path("eval_file"), eval_path)
                self.assertIsNone(alice_resolver.get_string("optional_note"))
                mock_run.assert_not_called()

            statuses_a = {d.resource_id: d.status for d in report_a.diagnostics}
            self.assertEqual(statuses_a["optional_note"], "OPTIONAL_MISSING")
            self.assertEqual(statuses_a["retired_old_id"], "BE020")

            self.assertNotIn(alice_secret, repr(report_a))
            safe_json = json.dumps(report_a.to_safe_dict())
            self.assertNotIn(alice_secret, safe_json)
            self.assertEqual(report_a.profile_label, ".devcraft/profiles/alice.toml")

            bob_secret = "sk-bob-global-secret-456"
            bob_profile = repo / ".devcraft" / "profiles" / "bob.toml"
            devcraft_env.write_profile_atomic(
                bob_profile,
                "schema_version = 1\n"
                'base_dir = "repo"\n\n'
                "[bindings.openai_key]\n"
                'strategy = "ambient"\n'
                'var = "OPENAI_API_KEY"\n\n'
                "[bindings.base_model]\n"
                'strategy = "ambient"\n'
                'var = "CLUSTER_MODEL_DIR"\n\n'
                "[bindings.eval_file]\n"
                'strategy = "local-path"\n'
                f'path = "{eval_path.as_posix()}"\n',
                anchor=repo,
            )
            bob_ok = devcraft_env.Resolver(
                repo,
                profile_name="bob",
                env={
                    "OPENAI_API_KEY": bob_secret,
                    "CLUSTER_MODEL_DIR": mnt_model.as_posix(),
                },
            )
            self.assertTrue(bob_ok.doctor(check_git=False).ok)
            self.assertEqual(bob_ok.get_path("base_model"), mnt_model)

            bob_slurm_stripped = devcraft_env.Resolver(repo, profile_name="bob", env={})
            slurm_report = bob_slurm_stripped.doctor(check_git=False)
            self.assertFalse(slurm_report.ok)
            statuses_slurm = {d.resource_id: d.status for d in slurm_report.diagnostics}
            self.assertEqual(statuses_slurm["openai_key"], "BE011")
            self.assertEqual(statuses_slurm["base_model"], "BE011")

    def test_missing_marker_symlink_escape_hash_mismatch_and_profile_guards(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            payload, _ = self._create_project(repo)

            empty_model = tmp_path / "empty_model"
            empty_model.mkdir()
            eval_ok = tmp_path / "eval.bin"
            eval_ok.write_bytes(payload)

            profile = repo / ".devcraft" / "profiles" / "default.toml"
            devcraft_env.write_profile_atomic(
                profile,
                "schema_version = 1\n"
                '[bindings.openai_key]\nstrategy = "ambient"\nvar = "K"\n'
                f'[bindings.base_model]\nstrategy = "local-path"\npath = "{empty_model.as_posix()}"\n'
                f'[bindings.eval_file]\nstrategy = "local-path"\npath = "{eval_ok.as_posix()}"\n',
                anchor=repo,
            )
            rep_marker = devcraft_env.Resolver(repo, env={"K": "val"}).doctor(
                check_git=False
            )
            self.assertFalse(rep_marker.ok)
            self.assertEqual(
                {d.resource_id: d.status for d in rep_marker.diagnostics}["base_model"],
                "BE018",
            )

            external_secret = tmp_path / "outside.json"
            external_secret.write_text("{}\n", encoding="utf-8")
            (empty_model / "config.json").symlink_to(external_secret)
            rep_escape = devcraft_env.Resolver(repo, env={"K": "val"}).doctor(
                check_git=False
            )
            self.assertFalse(rep_escape.ok)
            self.assertEqual(
                {d.resource_id: d.status for d in rep_escape.diagnostics}["base_model"],
                "BE018",
            )

            broken_link = tmp_path / "dangling_model"
            broken_link.symlink_to(tmp_path / "does_not_exist")
            wrong_file = tmp_path / "wrong_eval.bin"
            wrong_file.write_bytes(b"corrupted-bytes")
            devcraft_env.write_profile_atomic(
                profile,
                "schema_version = 1\n"
                '[bindings.openai_key]\nstrategy = "ambient"\nvar = "K"\n'
                f'[bindings.base_model]\nstrategy = "local-path"\npath = "{broken_link.as_posix()}"\n'
                f'[bindings.eval_file]\nstrategy = "local-path"\npath = "{wrong_file.as_posix()}"\n',
                anchor=repo,
            )
            rep_broken = devcraft_env.Resolver(repo, env={"K": "val"}).doctor(
                check_git=False
            )
            self.assertFalse(rep_broken.ok)
            statuses = {d.resource_id: d.status for d in rep_broken.diagnostics}
            self.assertEqual(statuses["base_model"], "BE016")
            self.assertEqual(statuses["eval_file"], "BE019")

            pasted_secret = "sk-pasted-in-wrong-field-999"
            bad_prof = tmp_path / "bad_profile.toml"
            bad_prof.write_text(
                f'schema_version = 1\nbase_dir = "{pasted_secret}"\n[bindings]\n',
                encoding="utf-8",
            )
            with self.assertRaises(devcraft_env.DevcraftEnvError) as bad_ctx:
                devcraft_env.load_profile(bad_prof)
            self.assertEqual(bad_ctx.exception.code, "BE002")
            self.assertNotIn(pasted_secret, bad_ctx.exception.message)

            sym_profile = repo / ".devcraft" / "profiles" / "sym.toml"
            sym_profile.symlink_to(tmp_path / "target.toml")
            with self.assertRaises(devcraft_env.DevcraftEnvError) as sym_ctx:
                devcraft_env.write_profile_atomic(
                    sym_profile, "schema_version = 1\n", anchor=repo
                )
            self.assertEqual(sym_ctx.exception.code, "BE002")

            alt_repo = tmp_path / "alt_repo"
            alt_repo.mkdir()
            outside_dir = tmp_path / "outside_dir"
            outside_dir.mkdir()
            (alt_repo / ".devcraft").symlink_to(outside_dir)
            with self.assertRaises(devcraft_env.DevcraftEnvError) as parent_ctx:
                devcraft_env.write_profile_atomic(
                    alt_repo / ".devcraft" / "profiles" / "default.toml",
                    "schema_version = 1\n",
                    anchor=alt_repo,
                )
            self.assertEqual(parent_ctx.exception.code, "BE002")


class TestCoexistenceFixtures(unittest.TestCase):
    def _write_i18n_pair(self, md_path: Path, en_text: str, zh_text: str) -> None:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(en_text, encoding="utf-8")
        zh_path = md_path.with_suffix(".zh.md")
        zh_path.write_text(zh_text, encoding="utf-8")
        digest = _sha256_bytes(md_path.read_bytes())
        i18n_path = md_path.with_suffix(".i18n.yaml")
        i18n_path.write_text(f"source_sha256: {digest}\n", encoding="utf-8")

    def test_coexistence_unified_contract_i18n_budget_submodule_and_ignores(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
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

            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.env\n.env.*\n!.env.example\n.devcraft/\n",
                encoding="utf-8",
            )
            (repo / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")

            (repo / "scripts").mkdir()
            shutil.copy2(CHECK_DOCS_SCRIPT, repo / "scripts" / "check-docs.sh")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\n"
                "Follow [docs/AGENTS.md](docs/AGENTS.md) for docs and "
                "[.config/devcraft.toml](.config/devcraft.toml) for local resources.\n"
                "Local bindings stay in `.devcraft/` and `.env.local`.\n",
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
                "# Target Repo\n\nDemo project combining all repository pillars.\n",
                "# 目标仓库\n\n组合仓库治理支柱的示例项目。\n",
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

            note_en = (
                "# Agent Note: Migrate local paths to devcraft contract\n\n"
                "Status: proposed\n\n"
                "## Problem\n\nScattered local paths break collaborator runs.\n\n"
                "## Proposal\n\nAdopt `.config/devcraft.toml` with one owning module.\n\n"
                "## Alternatives considered\n\nSingle shared `.env` file.\n\n"
                "## Acceptance criteria\n\nDoctor exits 0 on all profiles.\n\n"
                "## Risks\n\nMissing mounts on compute nodes.\n"
            )
            note_zh = (
                "# Agent Note: 迁移本地路径至 devcraft 契约\n\n"
                "Status: proposed\n\n"
                "## Problem\n\n分散的本地路径导致协作运行失败。\n\n"
                "## Proposal\n\n采用 `.config/devcraft.toml` 与单一归属模块。\n\n"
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

            for skill_name in ("env-bind", "env-doctor"):
                shutil.copytree(
                    REPO_ROOT / "skills" / "env" / skill_name,
                    repo / ".agents" / "skills" / skill_name,
                )

            _git(
                repo,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                str(sub_origin),
                "external/dep",
            )

            (repo / ".config").mkdir()
            (repo / ".config" / "devcraft.toml").write_text(
                "schema_version = 1\n\n"
                "[docs]\n"
                'kit_version = "0.2.0"\n'
                'language_mode = "i18n-en-zh"\n'
                'language_primary = "en"\n'
                "features = { notes = true, archive_seal = true, budgets = true }\n"
                'budgets = { "AGENTS.md" = 45 }\n'
                'submodule_external = ["external/dep"]\n\n'
                "[env.resources.openai_key]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "OPENAI_API_KEY"\n',
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "initial unified fixture")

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

            (repo / ".env.local").write_text(
                "OPENAI_API_KEY=sk-fixture-secret\n", encoding="utf-8"
            )
            devcraft_env.write_profile_atomic(
                repo / ".devcraft" / "profiles" / "default.toml",
                "schema_version = 1\n"
                '[bindings.openai_key]\nstrategy = "dotenv"\nfile = ".env.local"\nkey = "OPENAI_API_KEY"\n',
                anchor=repo,
            )
            rep_ok = devcraft_env.Resolver(repo).doctor(check_git=True)
            self.assertTrue(rep_ok.ok, msg=rep_ok.diagnostics)

            _git(repo, "add", "-f", ".env.local")
            rep_tracked = devcraft_env.Resolver(repo).doctor(check_git=True)
            self.assertFalse(rep_tracked.ok)
            self.assertIn("BE021", [d.status for d in rep_tracked.diagnostics])

    def test_cli_redaction_missing_git_and_additive_docs_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "reverse_repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")

            (repo / ".gitignore").write_text(
                ".agents/scratch/\n.devcraft/\n.env.local\n",
                encoding="utf-8",
            )
            secret_value = "sk-cli-must-never-appear-777"
            (repo / ".env.local").write_text(
                f"API_TOKEN={secret_value}\n", encoding="utf-8"
            )
            devcraft_env.write_profile_atomic(
                repo / ".devcraft" / "profiles" / "default.toml",
                "schema_version = 1\n"
                '[bindings.api_token]\nstrategy = "dotenv"\nfile = ".env.local"\nkey = "API_TOKEN"\n',
                anchor=repo,
            )

            (repo / "scripts").mkdir()
            shutil.copy2(CHECK_DOCS_SCRIPT, repo / "scripts" / "check-docs.sh")
            (repo / "AGENTS.md").write_text(
                "# AGENTS.md\n\n"
                "Resource contract: [.config/devcraft.toml](.config/devcraft.toml). "
                "Local profiles live under `.devcraft/`.\n"
                "Documentation standard: [docs/AGENTS.md](docs/AGENTS.md).\n",
                encoding="utf-8",
            )
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            (repo / "docs").mkdir()
            (repo / "docs" / "AGENTS.md").write_text(
                "# Documentation Standard\n\nSingle canonical tier per fact.\n",
                encoding="utf-8",
            )
            (repo / ".config").mkdir()
            (repo / ".config" / "devcraft.toml").write_text(
                "schema_version = 1\n\n"
                "[env.resources.api_token]\n"
                'type = "string"\n'
                "required = true\n"
                "sensitive = true\n"
                'consumer_key = "API_TOKEN"\n\n'
                "[docs]\n"
                'kit_version = "0.2.0"\n'
                'language_mode = "single-en"\n'
                'language_primary = "en"\n'
                "features = { notes = false, archive_seal = false, budgets = true }\n"
                'budgets = { "AGENTS.md" = 80 }\n',
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "reverse order fixture")

            sdk_env = dict(os.environ)
            sdk_src = str(Path(__file__).resolve().parents[1] / "src")
            sdk_env["PYTHONPATH"] = (
                f"{sdk_src}{os.pathsep}{sdk_env['PYTHONPATH']}"
                if sdk_env.get("PYTHONPATH")
                else sdk_src
            )
            val_proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "devcraft_env",
                    "validate-contract",
                    "--repo-root",
                    str(repo),
                ],
                env=sdk_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(val_proc.returncode, 0, msg=val_proc.stderr)

            doc_proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "devcraft_env",
                    "doctor",
                    "--repo-root",
                    str(repo),
                    "--json",
                ],
                env=sdk_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(doc_proc.returncode, 0, msg=doc_proc.stderr)
            self.assertNotIn(secret_value, doc_proc.stdout)
            self.assertNotIn(secret_value, doc_proc.stderr)
            payload = json.loads(doc_proc.stdout)
            self.assertTrue(payload["ok"])

            with mock.patch.object(
                subprocess, "run", side_effect=FileNotFoundError("git")
            ):
                rep_no_git_bin = devcraft_env.Resolver(repo).doctor(check_git=True)
                self.assertTrue(rep_no_git_bin.ok)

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
