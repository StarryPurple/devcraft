#!/usr/bin/env python3
"""Zero-dependency stdlib literature helper: arXiv, HF Papers, and citation ID verification."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

USER_AGENT = "devcraft-lit-scout/0.2 (https://github.com/StarryPurple/devcraft)"
ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
ARXIV_ID_RE = re.compile(r"^(?:arxiv:)?(\d{4}\.\d{4,5}|[a-z-]+/\d{7})(?:v\d+)?$", re.I)
DOI_RE = re.compile(r"^(?:doi:|https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", re.I)


def _default_arxiv_stamp() -> Path:
    uid = os.getuid() if hasattr(os, "getuid") else "user"
    return Path(tempfile.gettempdir()) / f"devcraft-lit-{uid}" / "arxiv-rate.stamp"


def _http_get(url: str, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return bytes(resp.read())


def _respect_arxiv_rate_limit(
    stamp_path: Path | None = None, min_interval: float = 3.0
) -> None:
    if min_interval <= 0:
        return
    target = stamp_path or _default_arxiv_stamp()
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    pst = os.lstat(parent)
    if not stat.S_ISDIR(pst.st_mode):
        raise OSError(f"rate-limit directory is not a real directory: {parent}")
    if hasattr(os, "getuid") and pst.st_uid != os.getuid():
        raise OSError(f"rate-limit directory owned by another user: {parent}")

    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o600)
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            raise OSError(f"rate-limit stamp is not a regular file: {target}")
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX)
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, 64).decode("utf-8", errors="replace").strip()
        if raw:
            try:
                wait = min_interval - (time.time() - float(raw))
                if wait > 0:
                    time.sleep(min(wait, min_interval))
            except ValueError:
                pass
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, f"{time.time():.6f}\n".encode("ascii"))
    finally:
        os.close(fd)


def _clean_ws(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _strip_doi_punct(raw_doi: str) -> str:
    doi = raw_doi.rstrip(".,;")
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1].rstrip(".,;")
    return doi


def parse_arxiv_atom(xml_bytes: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_bytes)
    papers: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ATOM_NS):
        raw_id = _clean_ws(entry.findtext("a:id", default="", namespaces=ATOM_NS))
        title = _clean_ws(entry.findtext("a:title", default="", namespaces=ATOM_NS))
        if not raw_id or not title or "api/errors" in raw_id:
            continue
        short_id = raw_id.rsplit("/abs/", 1)[-1]
        authors = [
            _clean_ws(a.findtext("a:name", default="", namespaces=ATOM_NS))
            for a in entry.findall("a:author", ATOM_NS)
        ]
        prim = entry.find("arxiv:primary_category", ATOM_NS)
        pdf_url = f"https://arxiv.org/pdf/{short_id}.pdf"
        for link in entry.findall("a:link", ATOM_NS):
            if link.attrib.get("title") == "pdf" and link.attrib.get("href"):
                pdf_url = link.attrib["href"]
        papers.append(
            {
                "arxiv_id": short_id,
                "title": title,
                "authors": [a for a in authors if a],
                "published": _clean_ws(entry.findtext("a:published", "", ATOM_NS))[:10],
                "primary_category": prim.attrib.get("term", "")
                if prim is not None
                else "",
                "abs_url": raw_id,
                "pdf_url": pdf_url,
                "doi": _clean_ws(entry.findtext("arxiv:doi", "", ATOM_NS)) or None,
                "comment": _clean_ws(entry.findtext("arxiv:comment", "", ATOM_NS))
                or None,
                "summary": _clean_ws(entry.findtext("a:summary", "", ATOM_NS)),
            }
        )
    return papers


def query_arxiv(
    *,
    query: str = "",
    id_list: str = "",
    max_results: int = 10,
    sort_by: str = "relevance",
) -> list[dict[str, Any]]:
    _respect_arxiv_rate_limit()
    params: dict[str, str] = {"max_results": str(max(1, min(max_results, 50)))}
    if query:
        params["search_query"] = query
        params["sortBy"] = sort_by
        params["sortOrder"] = "descending"
    if id_list:
        params["id_list"] = id_list
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    return parse_arxiv_atom(_http_get(url))


def query_hf_papers(
    *, query: str = "", daily: bool = False, limit: int = 15
) -> list[dict[str, Any]]:
    cap = max(1, min(limit, 50))
    if daily or not query:
        url = "https://huggingface.co/api/daily_papers"
    else:
        url = "https://huggingface.co/api/papers/search?" + urllib.parse.urlencode(
            {"q": query}
        )
    raw_items = json.loads(_http_get(url).decode("utf-8"))
    if not isinstance(raw_items, list):
        raise ValueError("unexpected HF Papers API response (expected JSON array)")
    out: list[dict[str, Any]] = []
    for item in raw_items[:cap]:
        p = item.get("paper", item) if isinstance(item, dict) else {}
        pid = str(p.get("id") or "")
        if not pid:
            continue
        out.append(
            {
                "arxiv_id": pid,
                "title": _clean_ws(str(p.get("title") or item.get("title") or "")),
                "published": str(p.get("publishedAt") or item.get("publishedAt") or "")[
                    :10
                ],
                "upvotes": int(p.get("upvotes") or item.get("upvotes") or 0),
                "github_repo": p.get("githubRepo") or item.get("githubRepo"),
                "github_stars": p.get("githubStars") or item.get("githubStars"),
                "url": f"https://huggingface.co/papers/{pid}",
                "summary": _clean_ws(
                    str(p.get("ai_summary") or p.get("summary") or "")
                ),
            }
        )
    return out


def verify_identifier(raw: str) -> dict[str, Any]:
    cleaned = raw.strip().lstrip("(")
    cleaned = _strip_doi_punct(cleaned)
    if "arxiv.org/" in cleaned.lower():
        cleaned = cleaned.rstrip("/").rsplit("/", 1)[-1].removesuffix(".pdf")
    m_arxiv = ARXIV_ID_RE.match(cleaned)
    if m_arxiv:
        aid = m_arxiv.group(1)
        try:
            hits = query_arxiv(id_list=aid, max_results=1)
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            return {
                "input": raw,
                "kind": "arxiv",
                "status": "ERROR",
                "detail": f"HTTP {code}",
            }
        except Exception as exc:
            return {
                "input": raw,
                "kind": "arxiv",
                "status": "ERROR",
                "detail": str(exc),
            }
        if not hits:
            return {"input": raw, "kind": "arxiv", "status": "NOT_FOUND"}
        h = hits[0]
        return {
            "input": raw,
            "kind": "arxiv",
            "status": "VERIFIED",
            "id": h["arxiv_id"],
            "title": h["title"],
            "year": h["published"][:4],
            "authors": h["authors"][:5],
            "url": h["abs_url"],
        }

    m_doi = DOI_RE.match(cleaned)
    if m_doi:
        doi = _strip_doi_punct(m_doi.group(1))
        enc = urllib.parse.quote(doi, safe="")
        try:
            payload = json.loads(
                _http_get(f"https://api.crossref.org/works/{enc}").decode("utf-8")
            )
            msg = payload.get("message", {})
            titles = msg.get("title") or []
            issued = (msg.get("issued", {}).get("date-parts") or [[None]])[0][0]
            authors = [
                f"{a.get('given', '')} {a.get('family', '')}".strip()
                for a in (msg.get("author") or [])[:5]
            ]
            return {
                "input": raw,
                "kind": "doi",
                "status": "VERIFIED",
                "id": doi,
                "title": _clean_ws(titles[0] if titles else ""),
                "year": str(issued) if issued else "",
                "authors": [a for a in authors if a],
                "url": f"https://doi.org/{doi}",
            }
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code != 404:
                return {
                    "input": raw,
                    "kind": "doi",
                    "status": "ERROR",
                    "detail": f"HTTP {code}",
                }
            try:
                oa_url = f"https://api.openalex.org/works/https://doi.org/{enc}"
                oa = json.loads(_http_get(oa_url).decode("utf-8"))
                authors = [
                    _clean_ws((a.get("author") or {}).get("display_name"))
                    for a in (oa.get("authorships") or [])[:5]
                ]
                return {
                    "input": raw,
                    "kind": "doi",
                    "status": "VERIFIED",
                    "id": doi,
                    "title": _clean_ws(
                        str(oa.get("display_name") or oa.get("title") or "")
                    ),
                    "year": str(oa.get("publication_year") or ""),
                    "authors": [a for a in authors if a],
                    "url": f"https://doi.org/{doi}",
                }
            except urllib.error.HTTPError as oa_exc:
                oa_code = oa_exc.code
                oa_exc.close()
                if oa_code == 404:
                    return {"input": raw, "kind": "doi", "status": "NOT_FOUND"}
                return {
                    "input": raw,
                    "kind": "doi",
                    "status": "ERROR",
                    "detail": f"HTTP {oa_code}",
                }
            except Exception as oa_err:
                return {
                    "input": raw,
                    "kind": "doi",
                    "status": "ERROR",
                    "detail": str(oa_err),
                }
        except Exception as exc:
            return {"input": raw, "kind": "doi", "status": "ERROR", "detail": str(exc)}

    return {"input": raw, "kind": "unknown", "status": "INVALID_FORMAT"}


def _emit(payload: dict[str, Any], out_path: str | None) -> None:
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if out_path:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            raise OSError(f"refusing to overwrite symlinked output path: {dest}")
        dest.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="lit_query.py", description="Keyless literature query helper"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ax = sub.add_parser("arxiv", help="Search or fetch metadata from arXiv Atom API")
    p_ax.add_argument("--query", default="")
    p_ax.add_argument("--id-list", default="")
    p_ax.add_argument("--max-results", type=int, default=10)
    p_ax.add_argument(
        "--sort-by",
        choices=["relevance", "submittedDate", "lastUpdatedDate"],
        default="relevance",
    )
    p_ax.add_argument("--out", default=None)

    p_hf = sub.add_parser(
        "hf-papers", help="Query Hugging Face Daily or Indexed Papers"
    )
    p_hf.add_argument("--query", default="")
    p_hf.add_argument("--daily", action="store_true")
    p_hf.add_argument("--limit", type=int, default=15)
    p_hf.add_argument("--out", default=None)

    p_vf = sub.add_parser(
        "verify", help="Verify arXiv IDs or DOIs against authoritative APIs"
    )
    p_vf.add_argument("identifiers", nargs="+")
    p_vf.add_argument("--out", default=None)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "arxiv":
            if not args.query and not args.id_list:
                ap.error("arxiv requires --query or --id-list")
            papers = query_arxiv(
                query=args.query,
                id_list=args.id_list,
                max_results=args.max_results,
                sort_by=args.sort_by,
            )
            _emit({"source": "arxiv", "count": len(papers), "papers": papers}, args.out)
            return 0
        if args.cmd == "hf-papers":
            papers = query_hf_papers(
                query=args.query, daily=args.daily, limit=args.limit
            )
            _emit(
                {"source": "hf-papers", "count": len(papers), "papers": papers},
                args.out,
            )
            return 0

        results = [verify_identifier(ident) for ident in args.identifiers]
        ok = all(r["status"] == "VERIFIED" for r in results)
        _emit({"ok": ok, "results": results}, args.out)
        return 0 if ok else 1
    except urllib.error.HTTPError as exc:
        code, reason = exc.code, exc.reason
        exc.close()
        print(f"lit_query: error: HTTP {code} ({reason})", file=sys.stderr)
        return 1
    except (
        urllib.error.URLError,
        TimeoutError,
        ET.ParseError,
        ValueError,
        OSError,
    ) as exc:
        print(f"lit_query: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
