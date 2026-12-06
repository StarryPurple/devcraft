#!/usr/bin/env python3
"""Offline unit tests for skills/research/lit-scout/scripts/lit_query.py."""

from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import time
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
LIT_SCRIPT = (
    REPO_ROOT / "skills" / "research" / "lit-scout" / "scripts" / "lit_query.py"
)

spec = importlib.util.spec_from_file_location("lit_query", LIT_SCRIPT)
assert spec is not None and spec.loader is not None
lit_query = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lit_query)

SAMPLE_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2303.04137v4</id>
    <published>2023-03-07T18:59:00Z</published>
    <title>Diffusion Policy:
      Visuomotor Policy Learning via Action Diffusion</title>
    <summary>We introduce Diffusion Policy for robot control.</summary>
    <author><name>Cheng Chi</name></author>
    <author><name>Shuran Song</name></author>
    <arxiv:primary_category term="cs.RO"/>
    <arxiv:doi>10.1177/02783649241273668</arxiv:doi>
    <arxiv:comment>RSS 2023</arxiv:comment>
    <link title="pdf" href="http://arxiv.org/pdf/2303.04137v4" rel="related" type="application/pdf"/>
  </entry>
</feed>
"""

EMPTY_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
</feed>
"""


def _http_404(url: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, 404, "Not Found", Message(), io.BytesIO(b""))


class TestLitScoutHelper(unittest.TestCase):
    def test_arxiv_parse_and_cli_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "arxiv.json"
            with (
                mock.patch.object(lit_query, "_respect_arxiv_rate_limit"),
                mock.patch.object(lit_query, "_http_get", return_value=SAMPLE_ATOM),
            ):
                rc = lit_query.main(
                    [
                        "arxiv",
                        "--query",
                        "ti:diffusion policy",
                        "--max-results",
                        "5",
                        "--out",
                        str(out_file),
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(payload["count"], 1)
            p = payload["papers"][0]
            self.assertEqual(p["arxiv_id"], "2303.04137v4")
            self.assertEqual(
                p["title"],
                "Diffusion Policy: Visuomotor Policy Learning via Action Diffusion",
            )
            self.assertEqual(p["authors"], ["Cheng Chi", "Shuran Song"])
            self.assertEqual(p["primary_category"], "cs.RO")
            self.assertEqual(p["doi"], "10.1177/02783649241273668")

    def test_arxiv_rate_limiter_respects_stamp_and_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            stamp = tmp_path / "priv" / "arxiv.stamp"
            lit_query._respect_arxiv_rate_limit(stamp_path=stamp, min_interval=0.01)
            t0 = time.monotonic()
            lit_query._respect_arxiv_rate_limit(stamp_path=stamp, min_interval=0.12)
            elapsed = time.monotonic() - t0
            self.assertGreaterEqual(elapsed, 0.08)

            real_file = tmp_path / "real.txt"
            real_file.write_text("keep", encoding="utf-8")
            sym_stamp = tmp_path / "priv" / "sym.stamp"
            sym_stamp.symlink_to(real_file)
            with self.assertRaises(OSError):
                lit_query._respect_arxiv_rate_limit(
                    stamp_path=sym_stamp, min_interval=0.1
                )
            self.assertEqual(real_file.read_text(encoding="utf-8"), "keep")

    def test_sici_doi_balanced_parens_and_clean_cli_errors(self) -> None:
        self.assertEqual(
            lit_query._strip_doi_punct("10.1002/(SICI)1097-0258(1998)17)"),
            "10.1002/(SICI)1097-0258(1998)17",
        )
        self.assertEqual(
            lit_query._strip_doi_punct("10.1002/(SICI)1097(1999)"),
            "10.1002/(SICI)1097(1999)",
        )
        err_buf = io.StringIO()
        with (
            mock.patch.object(lit_query, "_respect_arxiv_rate_limit"),
            mock.patch.object(
                lit_query, "_http_get", side_effect=OSError("network down")
            ),
            mock.patch("sys.stderr", err_buf),
        ):
            rc = lit_query.main(["arxiv", "--query", "vla"])
        self.assertEqual(rc, 1)
        self.assertIn("lit_query: error: network down", err_buf.getvalue())

    def test_hf_papers_daily_and_search(self) -> None:
        hf_payload = json.dumps(
            [
                {
                    "paper": {
                        "id": "2410.24221",
                        "title": "pi0: A Vision-Language-Action Flow Model",
                        "publishedAt": "2024-10-31T00:00:00.000Z",
                        "upvotes": 180,
                        "githubRepo": "https://github.com/Physical-Intelligence/openpi",
                        "githubStars": 4200,
                        "ai_summary": "Flow matching VLA architecture.",
                    }
                }
            ]
        ).encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "hf.json"
            with mock.patch.object(lit_query, "_http_get", return_value=hf_payload):
                rc = lit_query.main(
                    ["hf-papers", "--daily", "--limit", "5", "--out", str(out_file)]
                )
            self.assertEqual(rc, 0)
            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["papers"][0]["arxiv_id"], "2410.24221")
            self.assertEqual(data["papers"][0]["github_stars"], 4200)

    def test_verify_arxiv_crossref_openalex_fallback_and_missing(self) -> None:
        crossref_ok = json.dumps(
            {
                "message": {
                    "title": ["Attention Is All You Need"],
                    "issued": {"date-parts": [[2017, 12]]},
                    "author": [{"given": "Ashish", "family": "Vaswani"}],
                }
            }
        ).encode("utf-8")
        openalex_ok = json.dumps(
            {
                "display_name": "Zenodo Robotics Dataset",
                "publication_year": 2025,
                "authorships": [{"author": {"display_name": "Alice Zhang"}}],
            }
        ).encode("utf-8")

        def fake_get(url: str, timeout: float = 20.0) -> bytes:
            _ = timeout
            if "export.arxiv.org" in url and "2303.04137" in url:
                return SAMPLE_ATOM
            if "export.arxiv.org" in url:
                return EMPTY_ATOM
            if "api.crossref.org" in url and "10.5555" in url:
                return crossref_ok
            if "api.crossref.org" in url:
                raise _http_404(url)
            if "api.openalex.org" in url and "10.5281" in url:
                return openalex_ok
            raise _http_404(url)

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(lit_query, "_respect_arxiv_rate_limit"),
            mock.patch.object(lit_query, "_http_get", side_effect=fake_get),
        ):
            out_ok = Path(tmp) / "verify_ok.json"
            rc_ok = lit_query.main(
                [
                    "verify",
                    "https://arxiv.org/pdf/2303.04137.pdf",
                    "DOI:10.5555/3295222.3295349",
                    "10.5281/zenodo.999999",
                    "--out",
                    str(out_ok),
                ]
            )
            self.assertEqual(rc_ok, 0)
            verified = json.loads(out_ok.read_text(encoding="utf-8"))
            self.assertTrue(verified["ok"])
            self.assertEqual(
                [r["status"] for r in verified["results"]], ["VERIFIED"] * 3
            )
            self.assertEqual(verified["results"][2]["title"], "Zenodo Robotics Dataset")

            out_fail = Path(tmp) / "verify_fail.json"
            rc_fail = lit_query.main(
                [
                    "verify",
                    "arXiv:9999.99999",
                    "10.9999/missing",
                    "bad-id",
                    "--out",
                    str(out_fail),
                ]
            )
            self.assertEqual(rc_fail, 1)
            failed = json.loads(out_fail.read_text(encoding="utf-8"))
            self.assertFalse(failed["ok"])
            self.assertEqual(
                [r["status"] for r in failed["results"]],
                ["NOT_FOUND", "NOT_FOUND", "INVALID_FORMAT"],
            )


if __name__ == "__main__":
    unittest.main()
