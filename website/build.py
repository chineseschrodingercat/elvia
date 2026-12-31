"""Build the validated collection and maintained website presentation."""

from __future__ import annotations

import argparse
import hashlib
import json
from html import escape
from pathlib import Path

from elvia.search_pages import prepare_index, write_sitemap
from elvia.site import build_site
from website.discovery import READING_RELEASE, directories, last_modified, related_links
from website.illustrations import (
    THUMBNAIL,
    figure,
    load_places,
    locator,
    plain_title,
)
from website.reading_intro import describe, introduction

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ORIGIN = "https://elvia-atlas.org"
COLLECTIONS = ("neurips2025", "icml2025", "math2025")
PUBLIC_PAGES = (
    "/",
    "/project.html",
    "/contact.html",
    "/participate.html",
    "/research-review-platforms.html",
    "/report-templates.html",
    "/exemplary-cases.html",
    "/privacy.html",
    "/terms.html",
)


def write_paper_map(output: Path, records) -> None:
    """Publish the map positions with the titles the browser shows."""
    places = load_places()
    width, height = places["frame"]
    points = [
        [
            round(x / width * 100, 3),
            round(y / height * 100, 3),
            plain_title(record["source"]["title"]),
            f"{record['audit']['venue']} {record['audit']['year']}",
            record["case_id"],
        ]
        for record in records
        if (place := places["positions"].get(record["case_id"]))
        for x, y in [place]
    ]
    payload = {
        "format_version": "1",
        "frame": [width, height],
        "thumbnail": THUMBNAIL,
        "points": points,
    }
    (output / "paper-map.json").write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8"
    )


def illustrate_case(html: str, record, places) -> str:
    """Open the static case page with its paper marked on the map."""
    start = html.index('<p class="detail-publication">')
    title = html.index('<h1 id="detail-title"')
    end = html.index("</h1>", title) + len("</h1>")
    lead = html[start:title]
    publication, badges = lead.split("</p>", 1)
    long = len(record["source"]["title"]) > 60
    heading = publication + "</p>" + html[title:end] + badges
    band = (
        f'<div class="case-hero{" long-title" if long else ""}">'
        '<div class="case-hero-text">'
        + heading.strip()
        + "</div>"
        + locator(places["positions"].get(record["case_id"]))
        + "</div>"
    )
    findings = '<section class="key-findings"'
    rest = html[end:].replace(
        findings, figure(record["case_id"], record["revision"]) + findings, 1
    )
    return html[:start] + band + rest


def build(output: Path, reader_library: Path | None = None) -> int:
    count = build_site(
        [ROOT / "studies" / name / "records" for name in COLLECTIONS],
        output,
        reader_library=reader_library,
        public_base_url=PUBLIC_ORIGIN + "/atlas/",
    )
    for source in (ROOT / "website/atlas-assets").iterdir():
        if source.name not in {"atlas.css", "atlas.js", "index.html"}:
            raise ValueError("Unexpected presentation asset")
        (output / source.name).write_bytes(source.read_bytes())
    payload = json.loads((output / "data.json").read_text("utf-8"))
    places = load_places()
    indexes = directories(output, payload["records"])
    related = related_links(payload["records"])
    for record in payload["records"]:
        page = output / "cases" / (record["case_id"] + ".html")
        html = page.read_text("utf-8")
        html = html.replace("</nav>", '<a href="/contact.html">Contact</a></nav>', 1)
        html = html.replace("base-uri 'none';", "connect-src 'self'; base-uri 'none';")
        html = html.replace(
            "</head>",
            '<link rel="stylesheet" href="/paper-availability.css?v=illustrated-1">'
            '<script defer src="/paper-availability.js"></script></head>',
        )
        html = html.replace(
            '<section class="key-findings"',
            '<aside class="paper-availability" data-paper-availability="'
            + escape(record["case_id"])
            + '" aria-label="Contribution availability">'
            '<p role="status">Checking whether this paper is available… '
            "The editor verifies availability before reserving it.</p></aside>"
            '<section class="key-findings"',
        )
        html = illustrate_case(html, record, places)
        note = payload.get("case_notes", {}).get(record["case_id"], {})
        intro = introduction(record, note)
        html = describe(html, intro, record["source"]["title"])
        if intro["coverage"] == "report_summary":
            start = html.index('id="reader-intro-title"')
            body = html.index("data-case-prose>", start) + len("data-case-prose>")
            html = (
                html[:body] + escape(intro["text"]) + html[html.index("</p>", body) :]
            )
        html = html.replace(
            "</main>", related.get(record["case_id"], "") + "</main>", 1
        )
        page.write_text(html, "utf-8")
    write_paper_map(output, payload["records"])
    prepare_index(output, payload, PUBLIC_ORIGIN + "/atlas/")
    write_sitemap(
        output,
        [PUBLIC_ORIGIN + path for path in PUBLIC_PAGES]
        + [PUBLIC_ORIGIN + "/atlas/"]
        + indexes
        + [
            PUBLIC_ORIGIN + "/atlas/cases/" + r["case_id"] + ".html"
            for r in payload["records"]
        ],
        last_modified={
            **dict.fromkeys(
                [
                    PUBLIC_ORIGIN + "/",
                    PUBLIC_ORIGIN + "/atlas/",
                    PUBLIC_ORIGIN + "/project.html",
                    *indexes,
                ],
                READING_RELEASE,
            ),
            **{
                PUBLIC_ORIGIN + "/atlas/cases/" + r["case_id"] + ".html": last_modified(
                    r
                )
                for r in payload["records"]
            },
        },
    )
    files = [
        {
            "path": p.relative_to(output).as_posix(),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        for p in sorted(output.rglob("*"))
        if p.is_file()
        and p.relative_to(output).as_posix()
        not in {"manifest.json", "integration-files.json"}
    ]
    (output / "manifest.json").write_text(
        json.dumps(
            {"format_version": "1", "case_count": count, "files": files}, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    files.append(
        {
            "path": "manifest.json",
            "sha256": hashlib.sha256(
                (output / "manifest.json").read_bytes()
            ).hexdigest(),
        }
    )
    (output / "integration-files.json").write_text(
        json.dumps({"schema_version": 1, "files": files}, indent=2) + "\n",
        encoding="utf-8",
    )
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "website/preview/site/atlas"
    )
    parser.add_argument(
        "--reader-library",
        type=Path,
        help="Verified public PDFs and published revision manifest",
    )
    args = parser.parse_args()
    print(f"Built {build(args.output, args.reader_library)} records into {args.output}")
