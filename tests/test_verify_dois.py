from __future__ import annotations

import json
from pathlib import Path

from scripts.verify_dois import format_doi_check_markdown, main as verify_main, verify_all_dois


def test_verify_dois_offline_fixture_match_and_mismatch(tmp_path: Path) -> None:
    # Build minimal local repo tree with a matching DOI and a mismatched-author DOI
    repo = tmp_path / "repo"
    (repo / "data" / "templates").mkdir(parents=True)
    (repo / "data" / "agent" / "playbooks").mkdir(parents=True)
    (repo / "docs").mkdir(parents=True)
    (repo / "paper").mkdir(parents=True)

    (repo / "data" / "templates" / "sample.json").write_text(
        json.dumps({"description": "Test doi:10.1000/valid.one"}), encoding="utf-8"
    )
    (repo / "paper" / "paper.bib").write_text(
        """
@article{ValidOne,
  author = {Singh, Shweta and Dhar, Atul and Powar, Satvasheel},
  title = {Sample solar paper},
  journal = {Journal of Environmental Management},
  year = {2024},
  volume = {366},
  pages = {121755},
  doi = {10.1000/valid.one}
}
""",
        encoding="utf-8",
    )

    good_fixture = tmp_path / "good.json"
    good_fixture.write_text(
        json.dumps(
            {
                "10.1000/valid.one": {
                    "title": ["Sample solar paper"],
                    "author": [
                        {"given": "Shweta", "family": "Singh"},
                        {"given": "Atul", "family": "Dhar"},
                        {"given": "Satvasheel", "family": "Powar"},
                    ],
                    "container-title": ["Journal of Environmental Management"],
                    "volume": "366",
                    "article-number": "121755",
                    "published-print": {"date-parts": [[2024, 8]]},
                }
            }
        ),
        encoding="utf-8",
    )
    recs_ok = verify_all_dois(root=repo, fixture_path=good_fixture)
    assert len(recs_ok) == 1
    assert recs_ok[0].status == "match"
    assert "Dhar" in recs_ok[0].author_families

    bad_fixture = tmp_path / "bad.json"
    bad_fixture.write_text(
        json.dumps(
            {
                "10.1000/valid.one": {
                    "title": ["Sample solar paper"],
                    "author": [
                        {"given": "Shweta", "family": "Singh"},
                        {"given": "Atul", "family": "DifferentAuthor"},
                    ],
                    "container-title": ["Journal of Environmental Management"],
                    "volume": "366",
                    "article-number": "121755",
                    "published-print": {"date-parts": [[2024, 8]]},
                }
            }
        ),
        encoding="utf-8",
    )
    recs_bad = verify_all_dois(root=repo, fixture_path=bad_fixture)
    assert recs_bad[0].status == "mismatch"
    md = format_doi_check_markdown(recs_bad)
    assert "## Needs Owner Action" in md
    assert "DifferentAuthor" in md

    out_md = tmp_path / "doi_out.md"
    rc = verify_main(["--fixture", str(good_fixture), "--write-md", str(out_md)])
    assert rc == 1  # repo's own DOIs are absent from good_fixture -> flagged cleanly
    assert out_md.exists()
