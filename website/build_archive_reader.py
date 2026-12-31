"""Build the reader for the cases in the published Atlas manifest."""

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from html import escape
from pathlib import Path
from types import SimpleNamespace

from elvia.case_notes import prepare_case_notes
from elvia.math_presentation import prepare_presentation
from elvia.reader import prepare_reader
from elvia.site import _public
from elvia.statement_catalog import prepare_statement_notes
from website.archive_preview import science, views
from website.archive_preview.workflow import ROOT
from website.reading_intro import describe, introduction


def pack(value):
    return gzip.compress(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(),
        compresslevel=6,
        mtime=0,
    )


def externalize_title_styles(heading):
    # The production CSP permits same-origin stylesheets, not inline styles.
    rules = {}

    def layout(match):
        declarations = match[1]
        if not re.fullmatch(r"[-a-zA-Z0-9:;.,#%() +]+", declarations):
            raise ValueError("Invalid KaTeX layout declarations")
        key = hashlib.sha256(declarations.encode()).hexdigest()[:16]
        rules[key] = declarations
        return f' data-katex-layout="{key}"'

    return re.sub(r' style="([^"]+)"', layout, heading), rules


def build_one(args):
    record, folder, catalogs, static = args
    cid, rev = record["case_id"], record["revision"]
    if not _public(record):
        raise ValueError("Reader source is not public: " + cid)
    note = prepare_case_notes([record], catalog=catalogs["case-notes"])
    note = prepare_statement_notes(
        [record], note, catalogs["statement-presentations"]
    ).get(cid, {})
    reader = prepare_reader([record], catalogs["reader-catalog"]).get(cid, {})
    notation = prepare_presentation([record], catalog=catalogs["math-notation"])
    paper = {
        "note": note,
        "reader": reader,
        "notation": notation.get(cid, {}).get("replacements", []),
    }
    html = views.analysis(SimpleNamespace(papers={(cid, rev): paper}), record)
    old = static.read("cases/" + cid + ".html")
    if not old:
        raise ValueError("Missing verified original page: " + cid)
    head = old[0].decode().partition("</head>")[0]
    meta = "\n".join(
        re.findall(
            r'<meta name="(?:citation_[^"]+|description)"[^>]*>'
            r'|<link rel="canonical"[^>]*>',
            head,
        )
    )
    meta = describe(meta, introduction(record, note), record["source"]["title"])
    if views.assessment(record) == "no_issue_found" and (
        'class="case-problem"' in html or 'class="review-source"' not in html
    ):
        raise ValueError("Unexpected scoped analysis: " + cid)
    summary = {
        "case_id": cid,
        "revision": rev,
        "source": {"title": record["source"]["title"]},
        "audit": {
            k: record["audit"][k]
            for k in ("venue", "year", "authors", "landing_url", "outcome")
        },
        "concern": {"severity": record["concern"]["severity"]},
    }
    title = record["source"]["title"]
    heading = science.title_html(title, paper["notation"])
    rules = {}
    if heading != escape(title):
        summary["title_html"], rules = externalize_title_styles(heading)
    row = (cid, rev, pack(summary), pack(html), pack([record, note, reader]), meta)
    return row, rules


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    from atlas_static import AtlasStatic

    atlas = AtlasStatic(args.atlas)
    wanted = {
        path[6:-5]
        for path in atlas.files
        if re.fullmatch(r"cases/[-a-z0-9_]+\.html", path)
    }
    if not wanted:
        raise ValueError("No published Atlas manifest")
    args.out.touch(exist_ok=False)
    with (
        closing(sqlite3.connect(args.out)) as db,
        db,
        ThreadPoolExecutor(max_workers=6) as pool,
    ):
        db.execute(
            "CREATE TABLE pages(cid TEXT,rev INTEGER,summary BLOB,html BLOB,"
            "source BLOB,meta TEXT,PRIMARY KEY(cid,rev))"
        )
        db.execute("CREATE TABLE release(manifest TEXT NOT NULL)")
        db.execute("CREATE TABLE title_styles(css TEXT NOT NULL)")
        db.execute(
            "INSERT INTO release VALUES(?)",
            (
                hashlib.sha256(
                    (args.atlas / "integration-files.json").read_bytes()
                ).hexdigest(),
            ),
        )
        found = set()
        layout = {}
        for folder in sorted((ROOT / "studies").iterdir()):
            if not (folder / "records").is_dir():
                continue
            catalogs = {}
            for n in (
                "case-notes",
                "statement-presentations",
                "reader-catalog",
                "math-notation",
            ):
                file = folder / (n + ".json")
                catalogs[n] = json.loads(file.read_bytes()) if file.exists() else None
            if catalogs["math-notation"] is None:
                catalogs["math-notation"] = json.loads(
                    (ROOT / "src/elvia/web/math-notation.json").read_bytes()
                )
            jobs = []
            for path in sorted((folder / "records").glob("*.json")):
                record = json.loads(path.read_bytes())
                if record["case_id"] in wanted:
                    found.add(record["case_id"])
                    jobs.append((record, folder, catalogs, atlas))
            for row, rules in pool.map(build_one, jobs):
                db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)", row)
                layout.update(rules)
            print(folder.name, len(jobs), flush=True)
        css = "\n".join(
            f'.paper .katex [data-katex-layout="{key}"]{{{layout[key]}}}'
            for key in sorted(layout)
        )
        db.execute("INSERT INTO title_styles VALUES(?)", (css,))
        if (
            found != wanted
            or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        ):
            raise ValueError("Reader release did not cover the full published manifest")
        print("Validated", len(found), "published papers", flush=True)


if __name__ == "__main__":
    main()
