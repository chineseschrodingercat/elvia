"""Build a read-only demo copy of the ELVIA website that needs no server.

The main site is elvia-atlas.org and does not depend on this copy. The output is
plain files that any static host can serve. Every public page and all Atlas
records are included. Account, submission and author-update features need the
private service, so this copy sends those links to the main site.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from website.build import ROOT, build

MAIN_SITE = "https://elvia-atlas.org"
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

# Scripts that only talk to the private service. Pages still load them, so each
# is replaced by an empty file instead of being deleted.
SERVICE_SCRIPTS = (
    "home-entry.js",
    "participate-entry.js",
    "public-security.js",
    "visitor-access.js",
    "workspace.js",
)

HOME_NOTICE = f"""<div class="demo-notice">
<p class="container">This is a read-only demo copy. The full site is
<a href="{MAIN_SITE}/">elvia-atlas.org</a>.</p>
</div>"""

CONTRIBUTE_MAIN = """<main class="container workspace legal-page">
<div class="page-band"><h1>Contribute on the main site</h1>
<p class="lede">This is a read-only demo copy of ELVIA.</p></div>
<p>All {count:,} paper analyses are here to read and search. Accounts, reports,
corrections and author responses are handled on the main site.</p>
<p><a href="{main_site}/contribute.html">Go to elvia-atlas.org to contribute</a></p>
<p><a href="/atlas/">Back to the Atlas</a></p>
</main>"""


def replace_main(page: Path, main: str) -> None:
    """Swap a page's <main> for a plain notice, keeping its header."""
    source = (SITE / "project.html").read_text("utf-8")
    start, end = source.index("<main"), source.index("</main>") + len("</main>")
    html = source[:start] + main + source[end:]
    html = html.replace('content="index, follow"', 'content="noindex"', 1)
    page.write_text(html, "utf-8")


def send_accounts_to_main_site(output: Path) -> None:
    """Link account actions to the main site and drop the scripts behind them."""
    for name in SERVICE_SCRIPTS:
        (output / name).write_text("// Not used in the demo copy.\n", "utf-8")
    for page in output.glob("*.html"):
        html = page.read_text("utf-8")
        html = html.replace('href="/?view=', f'href="{MAIN_SITE}/?view=')
        page.write_text(html, "utf-8")

    home = output / "index.html"
    html = home.read_text("utf-8")
    if html.count('<main id="main">') != 1:
        raise SystemExit("The homepage layout changed. Update the demo notice.")
    html = html.replace('<main id="main">', f'<main id="main">\n{HOME_NOTICE}')
    home.write_text(html, "utf-8")
    with (output / "styles.css").open("a", encoding="utf-8") as styles:
        styles.write(
            "\n.demo-notice { padding: 10px 0; background: var(--deep); color: #fff; }"
            "\n.demo-notice a:hover { color: var(--gold); }\n"
        )


def release(output: Path) -> int:
    if output.exists():
        raise SystemExit(f"{output} already exists. Choose a new directory.")
    shutil.copytree(SITE, output, ignore=shutil.ignore_patterns("atlas"))
    count = build(output / "atlas")
    # robots.txt advertises the sitemap at the site root.
    shutil.copy2(output / "atlas/sitemap.xml", output / "sitemap.xml")
    (output / "paper-availability.js").write_text(AVAILABILITY_STUB, "utf-8")
    send_accounts_to_main_site(output)
    replace_main(
        output / "contribute.html",
        CONTRIBUTE_MAIN.format(count=count, main_site=MAIN_SITE),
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
