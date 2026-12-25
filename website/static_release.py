"""Build a read-only copy of the ELVIA website that needs no server.

Every public page and all Atlas records are included. Account, submission and
author-update features need the private service, so this copy removes their live
status widgets and points contributors to GitHub issues instead.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from website.build import ROOT, build

ISSUES = "https://github.com/chineseschrodingercat/elvia/issues"
SITE = ROOT / "website/preview/site"

# Same interface as paper-availability.js, with nothing to load.
AVAILABILITY_STUB = """(() => {
  window.ELVIA_PAPER_STATUS = {
    attach(node) { node.remove(); },
    catalog() { return Promise.resolve({}); },
  };
  document.querySelectorAll('[data-paper-availability]').forEach(n => n.remove());
})();
"""

CONTRIBUTE_MAIN = """<main class="container workspace legal-page">
<h1>Contribute through GitHub</h1>
<p class="lede">This is the read-only edition of ELVIA.</p>
<p>All {count:,} paper analyses are here to read and search. To report an error, send a
correction or add evidence, <a href="{issues}">open an issue on GitHub</a> and
include the case ID shown on the paper's page.</p>
<p>The account and submission service is part of the
<a href="https://github.com/chineseschrodingercat/elvia/tree/main/website">open
source code</a>. It is not running on this copy.</p>
<p><a href="/atlas/">Back to the Atlas</a></p>
</main>"""


def replace_main(page: Path, main: str) -> None:
    """Swap a page's <main> for a plain notice, keeping its header."""
    source = (SITE / "project.html").read_text("utf-8")
    start, end = source.index("<main"), source.index("</main>") + len("</main>")
    html = source[:start] + main + source[end:]
    html = html.replace('content="index, follow"', 'content="noindex"', 1)
    page.write_text(html, "utf-8")


def release(output: Path) -> int:
    if output.exists():
        raise SystemExit(f"{output} already exists. Choose a new directory.")
    shutil.copytree(SITE, output, ignore=shutil.ignore_patterns("atlas"))
    count = build(output / "atlas")
    (output / "paper-availability.js").write_text(AVAILABILITY_STUB, "utf-8")
    replace_main(
        output / "contribute.html",
        CONTRIBUTE_MAIN.format(count=count, issues=ISSUES),
    )
    size = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    if size > 950_000_000:
        raise SystemExit(f"{size / 1e6:.0f} MB is too close to the 1 GB Pages limit.")
    print(f"Built {count} records, {size / 1e6:.0f} MB, into {output}")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    release(parser.parse_args().output)
