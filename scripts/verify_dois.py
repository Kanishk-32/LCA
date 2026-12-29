"""Machine-verify DOIs across templates, playbooks, docs, paper.bib, and CITATION.cff via Crossref.

Usage:
    python scripts/verify_dois.py [--write-md docs/doi_check.md] [--fixture tests/fixtures/doi_mock.json]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Optional

import httpx

_ROOT = Path(__file__).resolve().parents[1]
_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")


@dataclass
class DoiRecord:
    doi: str
    locations: list[str]
    resolves: bool
    title: str
    first_author: str
    author_families: list[str]
    journal: str
    volume: str
    page_or_article: str
    year: str
    status: str  # "match" | "mismatch" | "not checked"
    notes: str


def extract_dois(root: Path = _ROOT) -> dict[str, list[str]]:
    """Collect unique DOIs from templates, playbooks, docs (except doi_check.md), paper.bib, CITATION.cff."""
    targets: list[Path] = []
    targets.extend(sorted((root / "data" / "templates").glob("*.json")))
    targets.extend(sorted((root / "data" / "agent" / "playbooks").glob("*.json")))
    targets.extend(
        p for p in sorted((root / "docs").glob("*.md")) if p.name != "doi_check.md"
    )
    for extra in (root / "paper" / "paper.bib", root / "CITATION.cff"):
        if extra.exists():
            targets.append(extra)

    found: dict[str, set[str]] = {}
    for path in targets:
        text = path.read_text(encoding="utf-8")
        for m in _DOI_RE.finditer(text):
            doi = m.group(0).rstrip(".,;)}>\"'")
            found.setdefault(doi, set()).add(str(path.relative_to(root)))
    return {doi: sorted(locs) for doi, locs in sorted(found.items())}


def parse_bibtex_expectations(bib_path: Path) -> dict[str, dict[str, str]]:
    """Extract simple {field = ...} expectations keyed by lowercase DOI from a .bib file."""
    if not bib_path.exists():
        return {}
    text = bib_path.read_text(encoding="utf-8")
    entries = re.split(r"(?=@\w+\{)", text)
    out: dict[str, dict[str, str]] = {}
    for entry in entries:
        doi_m = re.search(r"\bdoi\s*=\s*\{([^}]+)\}", entry, re.IGNORECASE)
        if not doi_m:
            continue
        doi = doi_m.group(1).strip().lower()
        fields: dict[str, str] = {}
        for key in ("author", "title", "journal", "booktitle", "publisher", "year", "volume", "pages"):
            fm = re.search(rf"\b{key}\s*=\s*\{{(.+?)\}}(?:,|\s*\n|\s*\}})", entry, re.IGNORECASE | re.DOTALL)
            if fm:
                val = fm.group(1).strip()
                val = val.replace("{", "").replace("}", "")
                fields[key] = re.sub(r"\s+", " ", val)
        out[doi] = fields
    return out


def fetch_crossref_work(
    doi: str,
    mailto: Optional[str] = None,
    fixture_map: Optional[dict[str, Any]] = None,
) -> tuple[bool, Optional[dict[str, Any]], str]:
    """Query Crossref REST API (or local fixture map) for a DOI."""
    if fixture_map is not None:
        item = fixture_map.get(doi) or fixture_map.get(doi.lower())
        if item is None:
            return False, None, "DOI absent from local fixture"
        if isinstance(item, dict) and item.get("error"):
            return False, None, str(item["error"])
        return True, item, ""

    params = {"mailto": mailto} if mailto else {}
    ua = f"EcoLens-DOI-Verifier/2.2.0 (mailto:{mailto})" if mailto else "EcoLens-DOI-Verifier/2.2.0"
    try:
        resp = httpx.get(
            f"https://api.crossref.org/works/{doi}",
            params=params,
            headers={"User-Agent": ua},
            timeout=12.0,
            follow_redirects=True,
        )
        if resp.status_code == 200:
            return True, resp.json().get("message", {}), ""
        return False, None, f"HTTP {resp.status_code}"
    except Exception as exc:
        return False, None, f"network error: {exc}"


def _norm_tokens(text: str) -> set[str]:
    import unicodedata

    folded = (text or "").replace("æ", "ae").replace("Æ", "Ae").replace("ø", "o").replace("Ø", "O")
    folded = unicodedata.normalize("NFKD", folded).encode("ascii", "ignore").decode("ascii")
    return {t for t in re.findall(r"[a-z0-9]+", folded.lower()) if len(t) > 1}


def _year_from_crossref(msg: dict[str, Any]) -> str:
    for key in ("published-print", "issued", "published-online", "created"):
        part = msg.get(key)
        if isinstance(part, dict):
            dp = part.get("date-parts")
            if dp and isinstance(dp, list) and dp[0]:
                return str(dp[0][0])
    return ""


def _compare_with_repo(
    doi: str,
    msg: dict[str, Any],
    bib_expect: Optional[dict[str, str]],
) -> tuple[str, str]:
    """Compare Crossref fields against paper.bib expectations cleanly."""
    families = [str(a.get("family") or "").strip() for a in msg.get("author", []) if a.get("family")]
    journal = "; ".join(msg.get("container-title") or msg.get("publisher") or [])
    volume = str(msg.get("volume") or "")
    page_art = str(msg.get("page") or msg.get("article-number") or "")
    year = _year_from_crossref(msg)

    mismatches: list[str] = []
    if bib_expect:
        # 1. First author family name check
        bib_auth = bib_expect.get("author", "")
        if bib_auth and families:
            first_fam_norm = _norm_tokens(families[0])
            bib_norm = _norm_tokens(bib_auth)
            if first_fam_norm and not (first_fam_norm <= bib_norm):
                mismatches.append(f"first author mismatch: repo='{bib_auth}' vs Crossref='{families[0]}'")
            # Verify every Crossref author listed explicitly only when the repository entry does not use "et al."
            if "et al" not in bib_auth.lower():
                for fam in families:
                    fam_toks = _norm_tokens(fam)
                    if fam_toks and not (fam_toks <= bib_norm):
                        mismatches.append(f"author '{fam}' missing/differs in paper.bib '{bib_auth}'")

        # 2. Year check
        exp_year = bib_expect.get("year", "").strip()
        if exp_year and year and exp_year != year:
            mismatches.append(f"year mismatch: repo={exp_year} vs Crossref={year}")

        # 3. Volume check
        exp_vol = bib_expect.get("volume", "").strip()
        if exp_vol and volume and exp_vol != volume:
            mismatches.append(f"volume mismatch: repo={exp_vol} vs Crossref={volume}")

        # 4. Page / article number check
        exp_pages = bib_expect.get("pages", "").strip().replace("--", "-")
        if exp_pages and page_art:
            cr_page = page_art.replace("--", "-")
            if exp_pages != cr_page and exp_pages not in cr_page and cr_page not in exp_pages:
                mismatches.append(f"pages/article mismatch: repo={exp_pages} vs Crossref={cr_page}")

        # 5. Journal / publisher check
        exp_journal = (bib_expect.get("journal") or "").strip()
        exp_pub = (bib_expect.get("publisher") or "").strip()
        cr_pub = str(msg.get("publisher") or "")
        if exp_journal and journal:
            ej_toks = _norm_tokens(exp_journal) - {"the", "of", "and", "in", "for", "on"}
            cj_toks = _norm_tokens(journal) - {"the", "of", "and", "in", "for", "on"}
            if ej_toks and cj_toks and not (ej_toks & cj_toks):
                mismatches.append(f"journal mismatch: repo='{exp_journal}' vs Crossref='{journal}'")
        elif exp_pub and (cr_pub or journal):
            ep_toks = _norm_tokens(exp_pub)
            cp_toks = _norm_tokens(f"{cr_pub} {journal}")
            if ep_toks and cp_toks and not (ep_toks & cp_toks):
                mismatches.append(f"publisher mismatch: repo='{exp_pub}' vs Crossref='{cr_pub or journal}'")

    if mismatches:
        return "mismatch", "; ".join(mismatches)
    return "match", "Crossref metadata matches repository citations"


def verify_all_dois(
    root: Path = _ROOT,
    mailto: Optional[str] = None,
    fixture_path: Optional[Path] = None,
    doi_locs_override: Optional[dict[str, list[str]]] = None,
) -> list[DoiRecord]:
    """Run Crossref verification across all repo DOIs (or local fixture override)."""
    fixture_map: Optional[dict[str, Any]] = None
    if fixture_path is not None:
        fixture_map = json.loads(fixture_path.read_text(encoding="utf-8"))

    doi_locs = doi_locs_override if doi_locs_override is not None else extract_dois(root)
    bib_expects = parse_bibtex_expectations(root / "paper" / "paper.bib")

    records: list[DoiRecord] = []
    for doi, locs in doi_locs.items():
        resolves, msg, err = fetch_crossref_work(doi, mailto=mailto, fixture_map=fixture_map)
        if not resolves or msg is None:
            is_net = "network error" in err
            status = "not checked" if is_net else "mismatch"
            records.append(
                DoiRecord(
                    doi=doi,
                    locations=locs,
                    resolves=False,
                    title="",
                    first_author="",
                    author_families=[],
                    journal="",
                    volume="",
                    page_or_article="",
                    year="",
                    status=status,
                    notes=err or "Could not resolve DOI",
                )
            )
            continue

        titles = msg.get("title") or []
        title = re.sub(r"\s+", " ", str(titles[0])).strip() if titles else ""
        families = [str(a.get("family") or "").strip() for a in msg.get("author", []) if a.get("family")]
        first_author = ""
        if msg.get("author"):
            a0 = msg["author"][0]
            first_author = f"{a0.get('given', '').strip()} {a0.get('family', '').strip()}".strip()
        journal = "; ".join(msg.get("container-title") or msg.get("publisher") or [])
        volume = str(msg.get("volume") or "")
        page_art = str(msg.get("page") or msg.get("article-number") or "")
        year = _year_from_crossref(msg)
        status, note = _compare_with_repo(doi, msg, bib_expects.get(doi.lower()))

        records.append(
            DoiRecord(
                doi=doi,
                locations=locs,
                resolves=True,
                title=title,
                first_author=first_author,
                author_families=families,
                journal=journal,
                volume=volume,
                page_or_article=page_art,
                year=year,
                status=status,
                notes=note,
            )
        )
    return records


def format_doi_check_markdown(records: list[DoiRecord]) -> str:
    """Format Crossref verification output as Markdown with a Needs owner action section."""
    issues = [r for r in records if r.status != "match"]
    lines = [
        "# Machine DOI Verification (`scripts/verify_dois.py`)",
        "",
        "Generated via the Crossref REST API (`https://api.crossref.org/works/<doi>`).",
        "",
        "## Needs Owner Action",
        "",
    ]
    if not issues:
        lines.append("None — all repository DOIs resolved and matched Crossref metadata cleanly.")
    else:
        for r in issues:
            lines.append(f"- `{r.doi}` (`{r.status}`): {r.notes} — cited in {', '.join(f'`{loc}`' for loc in r.locations)}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## Verification Table",
            "",
            "| DOI | Resolves | Year | Journal / Publisher | Vol | Page / Article | First Author | All Author Families | Title | Status | Notes |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for r in records:
        res_s = "yes" if r.resolves else "no"
        fams = ", ".join(r.author_families) if r.author_families else "-"
        title_clean = r.title.replace("|", "\\|") if r.title else "-"
        journal_clean = r.journal.replace("|", "\\|") if r.journal else "-"
        lines.append(
            f"| `{r.doi}` | {res_s} | {r.year or '-'} | {journal_clean} | {r.volume or '-'} | {r.page_or_article or '-'} | {r.first_author or '-'} | {fams} | {title_clean} | `{r.status}` | {r.notes} |"
        )

    lines.extend(["", "## Citation Locations", ""])
    for r in records:
        lines.append(f"- `{r.doi}`: {', '.join(f'`{loc}`' for loc in r.locations)}")
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify repository DOIs against Crossref REST API.")
    parser.add_argument(
        "--write-md",
        type=Path,
        default=_ROOT / "docs" / "doi_check.md",
        help="Write Markdown verification report to PATH (default: docs/doi_check.md).",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=None,
        help="Optional local JSON fixture mapping DOI -> Crossref message for offline tests.",
    )
    args = parser.parse_args(argv)
    mailto = os.environ.get("CROSSREF_MAILTO") or None
    records = verify_all_dois(root=_ROOT, mailto=mailto, fixture_path=args.fixture)
    md = format_doi_check_markdown(records)
    if args.write_md:
        args.write_md.parent.mkdir(parents=True, exist_ok=True)
        args.write_md.write_text(md, encoding="utf-8")
        print(f"Wrote DOI check report -> {args.write_md} ({len(records)} DOIs)")
    else:
        print(md, end="")

    bad = [r for r in records if r.status != "match"]
    for r in bad:
        print(f"FLAGGED: {r.doi} [{r.status}] -> {r.notes}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
