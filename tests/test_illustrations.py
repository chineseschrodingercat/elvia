"""Pictures explain retained records. They must match them and stay optional."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from website.build import illustrate_case, write_paper_map  # noqa: E402
from website.illustrations import (  # noqa: E402
    FIGURES,
    figure,
    load_places,
    locator,
    plain_title,
)

SITE = ROOT / "website/preview/site"
PICTURE = re.compile(r"/(assets/illustrations/[\w.-]+)")


@pytest.fixture(scope="module")
def records():
    found = {}
    for collection in ("math2025", "icml2025", "neurips2025"):
        for path in (ROOT / "studies" / collection / "records").glob("*.json"):
            record = json.loads(path.read_text("utf-8"))
            latest = found.get(record["case_id"])
            if not latest or latest["revision"] < record["revision"]:
                found[record["case_id"]] = record
    return found


def test_every_published_paper_has_one_position_inside_the_frame(records):
    places = load_places()
    width, height = places["frame"]
    assert set(places["positions"]) == set(records)
    for x, y in places["positions"].values():
        assert 0 < x < width and 0 < y < height


def test_published_map_names_each_paper_and_links_its_record(tmp_path, records):
    write_paper_map(tmp_path, records.values())
    payload = json.loads((tmp_path / "paper-map.json").read_text("utf-8"))
    assert len(payload["points"]) == len(records)
    for x, y, title, venue, case_id in payload["points"]:
        assert 0 < x < 100 and 0 < y < 100
        assert title and not re.search(r"[\\{}]|\$.*\$", title), title
        assert venue.endswith(str(records[case_id]["audit"]["year"]))


def test_paper_without_a_position_still_builds(tmp_path):
    write_paper_map(
        tmp_path,
        [
            {
                "case_id": "new-paper",
                "source": {"title": "New"},
                "audit": {"venue": "Venue", "year": 2026},
            }
        ],
    )
    assert json.loads((tmp_path / "paper-map.json").read_text("utf-8"))["points"] == []
    assert "locator-pin" not in locator(None)
    assert 'aria-hidden="true"' in locator(None)


def test_plain_titles_read_without_tex():
    assert plain_title(r"$\mathbb{H}^{p,q}$-Convex  sets") == "H^p,q-Convex sets"
    assert plain_title("Costs $5 more") == "Costs $5 more"


def test_figures_are_bound_to_the_exact_record_revision(records):
    for case_id, (revision, _, _) in FIGURES.items():
        assert records[case_id]["revision"] == revision
        assert "Illustration of the preliminary analysis" in figure(case_id, revision)
        assert figure(case_id, revision + 1) == ""
    assert figure("unknown", 1) == ""


def test_pages_show_the_same_figures_as_the_paper_records():
    guide = (SITE / "exemplary-cases.html").read_text("utf-8")
    home = (SITE / "index.html").read_text("utf-8")
    for case_id, (revision, _, _) in FIGURES.items():
        article = guide[guide.index(f'data-case-id="{case_id}"') :].split("</article>")
        assert figure(case_id, revision) in article[0]
    drawn = {picture for _, picture, _ in FIGURES.values()}
    shown = re.findall(r'<svg class="figure".*?</svg>', home)
    assert len(shown) == 3 and set(shown) <= drawn


def test_every_picture_on_a_page_exists():
    sources = [*SITE.glob("*.html"), *SITE.glob("*.css")]
    sources += (ROOT / "website/atlas-assets").glob("*.*")
    names = {
        name for path in sources for name in PICTURE.findall(path.read_text("utf-8"))
    }
    names |= set(
        PICTURE.findall(locator(None) + "".join(p for _, p, _ in FIGURES.values()))
    )
    assert names
    for name in names:
        assert (SITE / name).is_file(), name


@pytest.mark.parametrize("place", [[290, 212], [960, 500], [1630, 400]])
def test_the_paper_label_stays_on_the_map(place):
    drawn = locator(place)
    left = place[0] + float(re.search(r'<rect x="(-?[\d.]+)"', drawn)[1])
    assert left >= 0 and left + 176 <= load_places()["frame"][0]
    # The label always covers its own pointer.
    assert left < place[0] < left + 176
    assert "style=" not in drawn


def test_static_case_page_opens_with_the_paper_on_the_map(records):
    case_id = "math2025-0071"
    page = (
        '<main><p class="detail-publication">Venue</p><p class="badge">Major</p>'
        '<h1 id="detail-title">Title</h1><p>Authors</p>'
        '<section class="key-findings"></section></main>'
    )
    html = illustrate_case(page, records[case_id], load_places())
    assert html.count("<h1") == 1
    assert html.index("<h1") < html.index("Major") < html.index("locator-pin")
    assert html.index("case-figure") < html.index("key-findings")


def test_major_keeps_its_red_mark():
    for name in ("archive_preview/archive.css", "atlas-assets/atlas.css"):
        css = (ROOT / "website" / name).read_text("utf-8")
        rules = re.findall(r"[^{}]*[Mm]ajor[^{}]*\{([^}]*)\}", css)
        assert any("#862b30" in rule for rule in rules), name
