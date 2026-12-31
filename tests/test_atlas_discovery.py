"""The public reader and its directory must work without client-side search."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.mark.parametrize("prefix", ["math2025-0372", "icml2025-0002", "icml2025-0144"])
def test_article_has_a_real_result_with_scope_and_attribution(prefix):
    from types import SimpleNamespace

    from website.archive_delivery import unpack
    from website.archive_preview import views
    from website.build_archive_reader import build_one

    folder = ROOT / "studies" / prefix.split("-")[0]
    (path,) = (folder / "records").glob(prefix + "*.r1.json")
    record = json.loads(path.read_bytes())
    catalogs = {
        key: json.loads((folder / (key + ".json")).read_bytes())
        if (folder / (key + ".json")).is_file()
        else None
        for key in (
            "case-notes",
            "statement-presentations",
            "reader-catalog",
            "math-notation",
        )
    }
    fake = SimpleNamespace(
        read=lambda path: (
            b'<head><meta name="description" content="'
            b'Archived assessment: No Issue Found."></head>',
        )
    )
    (cid, rev, summary, body, source, meta), _ = build_one(
        (record, folder, catalogs, fake)
    )
    html = unpack(body)
    assert "No findings to report" not in html and "Archived assessment" not in meta
    assert "Independent review pending" in html
    assert "Inspected version" in html and "Download report files" in html
    assert "case-problem" not in html
    assert unpack(source)[0] == record
    if prefix == "icml2025-0002":
        from website.reading_intro import introduction

        _, note, _ = unpack(source)
        with pytest.raises(ValueError, match="summary source changed"):
            introduction(record, {**note, "report": ["A different report"]})
        newer = {**record, "revision": rev + 1}
        assert introduction(newer, note)["coverage"] != "report_summary"
    if prefix == "math2025-0372":
        assert "cylinder criterion" in html and "cylinder criterion" in meta
    elif prefix == "icml2025-0002":
        assert "governance" in html and "Figure 2" in html
    else:
        assert "Scope clarification" in html and "attention" in html
    env = SimpleNamespace(
        role="public", publication=None, metadata=meta, title_css_url=""
    )
    atlas = SimpleNamespace(
        versions={cid: {rev: unpack(summary)}}, papers={(cid, rev): {"html": html}}
    )
    page = views.reader(None, atlas, cid, "", env)
    assert "<title>ELVIA analysis" in page


def test_crawlable_directory_and_topic_links(tmp_path):
    from website.discovery import directories, last_modified, related_links

    def paper(n, title):
        return {
            "case_id": f"icml2025-{n:04d}",
            "source": {"title": title},
            "audit": {"venue": "ICML", "year": 2025, "authors": ["A & B"]},
            "created_at": "2026-10-24T00:00:00Z",
        }

    records = [
        paper(1, "Symplectic geometry & control"),
        paper(2, "Symplectic geometry <theory>"),
        paper(3, "Coral ecology"),
    ]
    urls = directories(tmp_path, records)
    assert urls == ["https://elvia-atlas.org/atlas/icml2025.html"]
    page = (tmp_path / "icml2025.html").read_text("utf-8")
    assert 'rel="canonical" href="' + urls[0] + '"' in page
    assert "geometry &lt;theory&gt;" in page and "A &amp; B" in page
    assert len(re.findall('href="/atlas/cases/', page)) == 3
    linked = related_links(records)
    first = linked["icml2025-0001"]
    assert "/atlas/cases/icml2025-0002.html" in first
    assert "0001.html" not in first and "0003.html" not in first
    assert first == related_links(list(reversed(records)))["icml2025-0001"]
    assert last_modified(records[0]) == "2026-12-31"
    assert (
        last_modified({**records[0], "created_at": "2027-02-03T02:01:01Z"})
        == "2027-02-03T02:01:01Z"
    )
