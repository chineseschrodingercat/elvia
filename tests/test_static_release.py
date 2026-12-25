from pathlib import Path

import pytest

from website import static_release


@pytest.fixture
def built(tmp_path, monkeypatch):
    def fake_build(output: Path) -> int:
        output.mkdir()
        (output / "index.html").write_text("atlas", "utf-8")
        return 7

    monkeypatch.setattr(static_release, "build", fake_build)
    output = tmp_path / "site"
    assert static_release.release(output) == 7
    return output


def test_public_pages_and_atlas_are_included(built):
    assert (built / "index.html").is_file()
    assert (built / "participate.html").is_file()
    assert (built / "atlas/index.html").read_text("utf-8") == "atlas"


def test_contribution_page_needs_no_service(built):
    page = (built / "contribute.html").read_text("utf-8")
    assert static_release.ISSUES in page
    assert "All 7 paper analyses" in page
    assert "workspace.js" not in page and "/api/" not in page
    assert 'content="noindex"' in page


def test_availability_widget_makes_no_requests(built):
    script = (built / "paper-availability.js").read_text("utf-8")
    assert "ELVIA_PAPER_STATUS" in script
    assert "fetch(" not in script


def test_existing_output_is_never_overwritten(built):
    with pytest.raises(SystemExit, match="already exists"):
        static_release.release(built)
