"""Serve the production archive through the existing authenticated website origin."""

import gzip
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from website.archive_preview import views
from website.archive_preview.server import accepts_gzip
from website.archive_preview.workflow import HERE, need, service
from website.discovery import related_links

ASSETS = {
    "archive.css": "text/css; charset=utf-8",
    "reading.js": "text/javascript; charset=utf-8",
    "evidence-bookmark.js": "text/javascript; charset=utf-8",
    "copy-text.js": "text/javascript; charset=utf-8",
    "SourceSerif4Variable-Roman.otf.woff2": "font/woff2",
    "SourceSans3VF-Upright.otf.woff2": "font/woff2",
}


def unpack(value):
    return json.loads(gzip.decompress(value))


@cache
def asset(name, compressed):
    source = (
        HERE.parents[1] / "src/elvia/web" / name
        if name.endswith(".woff2")
        else HERE / name
    )
    data = source.read_bytes()
    return (
        gzip.compress(data, compresslevel=6, mtime=0)
        if compressed and not name.endswith(".woff2")
        else data
    )


class ArchiveReader:
    def __init__(self, path, atlas):
        self.uri = Path(path).resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            manifest = db.execute("SELECT manifest FROM release").fetchone()[0]
            current = {
                cid: unpack(blob)
                for cid, blob in db.execute(
                    "SELECT cid,summary FROM pages ORDER BY cid,rev"
                )
            }
            ids = set(current)
            self.further = related_links(list(current.values()))
            has_styles = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='title_styles'"
            ).fetchone()
            layout = (
                db.execute("SELECT css FROM title_styles").fetchone()[0]
                if has_styles
                else ""
            )
        expected = hashlib.sha256(
            (atlas.root / "integration-files.json").read_bytes()
        ).hexdigest()
        cases = {
            p[6:-5] for p in atlas.files if re.fullmatch(r"cases/[-a-z0-9_]+\.html", p)
        }
        if manifest != expected or not ids or cases != ids:
            raise ValueError("The reader and published Atlas manifests differ.")
        self.title_css_url = "/atlas/vendor/katex/katex.min.css"
        self.title_css = {}
        if layout:
            base, _, _ = atlas.read("vendor/katex/katex.min.css")
            css = (
                base.replace(b"url(fonts/", b"url(/atlas/vendor/katex/fonts/")
                + b"\n"
                + layout.encode()
            )
            self.title_css = {False: css, True: gzip.compress(css, mtime=0)}
            self.title_css_url = (
                "/assets/title-math.css?v=" + hashlib.sha256(css).hexdigest()[:16]
            )

    def serve(self, handler, path):
        compressed = accepts_gzip(handler.headers.get("Accept-Encoding", ""))
        if path == "/assets/title-math.css" and self.title_css:
            headers = {
                "Vary": "Accept-Encoding",
                "Cache-Control": "public, max-age=31536000, immutable"
                if handler.path == self.title_css_url
                else "no-cache",
            }
            if compressed:
                headers["Content-Encoding"] = "gzip"
            handler.send(
                200, self.title_css[compressed], "text/css; charset=utf-8", headers
            )
            return True
        name = path.removeprefix("/assets/")
        if path.startswith("/assets/") and name in ASSETS:
            is_font = name.endswith(".woff2")
            headers = {
                "Cache-Control": "public, max-age=31536000, immutable"
                if is_font or handler.path == views.asset_url(name)
                else "no-cache",
            }
            if not is_font:
                headers["Vary"] = "Accept-Encoding"
                if compressed:
                    headers["Content-Encoding"] = "gzip"
            handler.send(
                200, asset(name, compressed and not is_font), ASSETS[name], headers
            )
            return True
        article = re.fullmatch(r"/atlas/cases/([-a-z0-9_]+)\.html", path)
        export = re.fullmatch(
            r"/paper-text/([-a-z0-9_]+)/v([1-9]\d{0,4})(?:/p([1-9]\d{0,3}))?/([a-z-]+)",
            path,
        )
        if not article and not export:
            return False
        cid = (article or export)[1]
        env = SimpleNamespace(
            role="public",
            staff=False,
            metadata='<meta name="robots" content="noindex,follow">',
            title_css_url=self.title_css_url,
        )
        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            if article:
                rows = db.execute(
                    "SELECT rev,summary FROM pages WHERE cid=?", (cid,)
                ).fetchall()
                need(rows, "Paper not found.", 404)
                versions = {rev: unpack(data) for rev, data in rows}
                with service.connect(handler.server.db_path) as workspace:
                    import author_editorial

                    env.publication = author_editorial.public(workspace, cid)
                    if hasattr(handler, "identify"):
                        user, _ = handler.identify(workspace)
                        env.staff = bool(
                            user and user["role"] in ("admin", "maintainer")
                        )
                query = parse_qs(urlsplit(handler.path).query)
                requested = query.get("version", [""])[0]
                view, _ = views.f.select_view(
                    versions, bool(env.publication), requested
                )
                rev = max(versions) if view == "author" else int(view[1:])
                meta, body = db.execute(
                    "SELECT meta,html FROM pages WHERE cid=? AND rev=?", (cid, rev)
                ).fetchone()
                env.metadata = meta
                env.further_reading = self.further.get(cid, "")
                atlas = SimpleNamespace(
                    versions={cid: versions},
                    papers={
                        (cid, rev): {"html": unpack(body) if view != "author" else ""}
                    },
                )
                html = views.reader(None, atlas, cid, requested, env)
            else:
                if hasattr(handler, "identify") and getattr(
                    handler.server, "db_path", None
                ):
                    try:
                        with service.connect(handler.server.db_path) as workspace:
                            user, _ = handler.identify(workspace)
                            env.staff = bool(
                                user and user["role"] in ("admin", "maintainer")
                            )
                    except OSError:
                        pass
                rev = int(export[2])
                row = db.execute(
                    "SELECT source FROM pages WHERE cid=? AND rev=?", (cid, rev)
                ).fetchone()
                need(row, "Version unavailable.", 404)
                record, note, reader = unpack(row[0])
                atlas = SimpleNamespace(
                    versions={cid: {rev: record}},
                    papers={(cid, rev): {"note": note, "reader": reader}},
                )
                html = views.paper_export(
                    atlas,
                    cid,
                    rev,
                    int(export[3]) if export[3] else None,
                    export[4],
                    env,
                )
        headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
        data = html.encode()
        if compressed:
            headers["Content-Encoding"] = "gzip"
            data = gzip.compress(data, compresslevel=5, mtime=0)
        handler.send(200, data, "text/html; charset=utf-8", headers)
        return True
