"""Run four loopback-only preview roles with a shared, isolated demo database."""

import argparse
import gzip
import mimetypes
import re
import secrets
import sqlite3
import threading
from contextlib import closing, contextmanager
from functools import lru_cache
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from . import views
from . import workflow as f


@contextmanager
def reader_database(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        yield db


def accepts_gzip(header):
    qualities = {}
    for item in header.lower().split(","):
        coding, _, parameter = item.strip().partition(";")
        try:
            qualities[coding] = (
                float(parameter.strip().removeprefix("q=")) if parameter else 1
            )
        except ValueError:
            qualities[coding] = 0
    return qualities.get("gzip", qualities.get("*", 0)) > 0


@lru_cache(maxsize=64)
def static_representation(file, compressed):
    data = file.read_bytes()
    etag = 'W/"' + sha256(data).hexdigest() + '"'
    if compressed:
        data = gzip.compress(data, compresslevel=5, mtime=0)
    return data, etag


class Handler(BaseHTTPRequestHandler):
    @property
    def env(self):
        return self.server.env

    def reply(
        self,
        status,
        data,
        kind="text/html; charset=utf-8",
        location="",
        *,
        cache_policy="no-store",
        headers=None,
    ):
        if isinstance(data, str):
            data = data.encode()
        headers = dict(headers or {})
        route = urlsplit(self.path).path
        public_html = (
            status == 200
            and self.command == "GET"
            and (
                route.startswith(("/atlas/cases/", "/paper-text/"))
                or route == "/papers"
            )
        )
        if public_html:
            headers["Vary"] = "Accept-Encoding"
            if accepts_gzip(self.headers.get("Accept-Encoding", "")):
                data = gzip.compress(data, compresslevel=5, mtime=0)
                headers["Content-Encoding"] = "gzip"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if status != 304:
            self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_policy)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
            "object-src 'none'",
        )
        if location:
            self.send_header("Location", location)
        self.end_headers()
        if data:
            self.wfile.write(data)

    def error_page(self, err):
        back = (
            "/admin"
            if self.env.role == "staff"
            else "/account"
            if self.env.role in ("author", "example")
            else "/preview"
        )
        body = (
            "<h1>Page unavailable</h1>"
            + views.paragraphs(str(err))
            + views.link("Go back", back)
        )
        self.reply(err.status, views.page("Page unavailable", body, self.env))

    def check_host(self):
        host = f"127.0.0.1:{self.server.server_port}"
        f.need(self.headers.get("Host") == host, "Use the local preview address.", 403)
        return host

    def asset(self, path):
        name = path.removeprefix("/assets/")
        root = f.ROOT / "src" / "elvia" / "web"
        if name in (
            "archive.css",
            "evidence-bookmark.js",
            "reading.js",
            "copy-text.js",
        ):
            file = f.HERE / name
        elif name in (
            "math.js",
            "case-page.js",
            "SourceSans3VF-Upright.otf.woff2",
            "SourceSerif4Variable-Roman.otf.woff2",
        ):
            file = root / name
        elif re.fullmatch(
            r"katex/(katex\.min\.(js|css)|fonts/[\w.-]+\.(woff2?|ttf))", name
        ):
            file = root / "vendor" / name
        else:
            raise f.reports.ReportError("Asset not found.", 404)
        f.need(file.is_file(), "Asset not found.", 404)
        compressible = file.suffix in (".css", ".js")
        compressed = compressible and accepts_gzip(
            self.headers.get("Accept-Encoding", "")
        )
        data, etag = static_representation(file, compressed)
        versioned = (
            self.path == views.asset_url(name) if file.parent == f.HERE else False
        )
        cache_policy = (
            "public, max-age=31536000, immutable" if versioned else "public, no-cache"
        )
        headers = {"ETag": etag}
        if compressible:
            headers["Vary"] = "Accept-Encoding"
        if compressed:
            headers["Content-Encoding"] = "gzip"
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if etag in self.headers.get("If-None-Match", "").split(", "):
            return self.reply(
                304, b"", kind, cache_policy=cache_policy, headers=headers
            )
        self.reply(200, data, kind, cache_policy=cache_policy, headers=headers)

    def actor(self, db):
        role = self.env.role
        f.need(
            role in ("author", "example"), "Open the author workspace to continue.", 403
        )
        return f.user(db, f.AUTHOR if role == "author" else f.EXAMPLE)

    def do_GET(self):  # noqa: N802
        try:
            self.check_host()
            parsed = urlsplit(self.path)
            path = parsed.path
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            env = self.env
            if path.startswith("/assets/"):
                return self.asset(path)
            if path == "/favicon.ico":
                return self.reply(204, b"")
            with reader_database(env.db_path) as db:
                if path == "/":
                    if env.reader_only:
                        return self.reply(303, "", location="/papers")
                    home = {"reader": views.case_url(f.DELIANG), "staff": "/admin"}.get(
                        env.role, "/account"
                    )
                    return self.reply(303, "", location=home)
                if path == "/contribute.html":
                    cid = query.get("case", "")
                    if (
                        query.get("view") == "author-update"
                        and cid in env.atlas.versions
                    ):
                        form_port = env.ports[
                            "author" if cid == f.DELIANG else "example"
                        ]
                        if env.role in ("author", "example"):
                            form_port = env.ports[env.role]
                        return self.reply(
                            303, "", location=views.url(form_port, "/edit/" + cid)
                        )
                    f.need(query.get("view") == "my-work", "Page not found.", 404)
                    account_port = env.ports[
                        "example" if env.role == "example" else "author"
                    ]
                    return self.reply(
                        303, "", location=views.url(account_port, "/account")
                    )
                if path == "/papers":
                    html = views.papers(env.atlas, env, db)
                elif match := re.fullmatch(
                    r"/paper-text/([-a-z0-9]+)/v([1-9][0-9]{0,4})(?:/p([1-9][0-9]{0,3}))?/([a-z-]+)",
                    path,
                ):
                    html = views.paper_export(
                        env.atlas,
                        match[1],
                        int(match[2]),
                        int(match[3]) if match[3] else None,
                        match[4],
                        env,
                    )
                elif path in ("/browse", "/preview"):
                    html = views.menu(env.atlas, env, browse=path == "/browse")
                elif match := re.fullmatch(r"/atlas/cases/([-a-z0-9]+)\.html", path):
                    cid = match[1]
                    f.need(cid in env.atlas.versions, "Unknown case.", 404)
                    html = views.reader(
                        db, env.atlas, cid, query.get("version", ""), env
                    )
                elif path == "/account":
                    message = {
                        "submitted": "Submitted for review.",
                        "unchanged": "Your submission already contains these details.",
                    }.get(query.get("done"), "")
                    html = views.work(db, env.atlas, self.actor(db), env, message)
                elif match := re.fullmatch(r"/edit/([-a-z0-9]+)", path):
                    html = views.edit(db, env.atlas, self.actor(db), match[1], env)
                elif path == "/admin" or re.fullmatch(r"/admin/[a-f0-9]{32}", path):
                    f.need(
                        env.role == "staff",
                        "Open the administrator preview to review submissions.",
                        403,
                    )
                    messages = {
                        "approve": "Published as the default case view.",
                        "return": "Returned to the author with your comment.",
                    }
                    html = (
                        views.admin(
                            db, env.atlas, env, messages.get(query.get("done"), "")
                        )
                        if path == "/admin"
                        else views.review(db, env.atlas, path.split("/")[-1], env)
                    )
                else:
                    raise f.reports.ReportError("Page not found.", 404)
            self.reply(200, html)
        except f.reports.ReportError as err:
            self.error_page(err)

    def do_POST(self):  # noqa: N802
        try:
            host = self.check_host()
            f.need(
                not self.env.reader_only,
                "Use the author or administrator workspace.",
                403,
            )
            f.need(
                self.headers.get("Origin") == "http://" + host,
                "Open the form in the local preview.",
                403,
            )
            f.need(
                self.headers.get_content_type() == "application/x-www-form-urlencoded",
                "Unexpected form encoding.",
            )
            size = self.headers.get("Content-Length", "")
            f.need(size.isdigit() and 0 < int(size) <= 80000, "Invalid form length.")
            data = {
                k: v[-1]
                for k, v in parse_qs(
                    self.rfile.read(int(size)).decode(),
                    keep_blank_values=True,
                    max_num_fields=20,
                ).items()
            }
            env = self.env
            f.need(
                secrets.compare_digest(data.get("csrf", ""), env.csrf),
                "Reload the form and try again.",
                403,
            )
            path = urlsplit(self.path).path
            with f.service.connect(env.db_path) as db:
                db.execute("BEGIN IMMEDIATE")
                if match := re.fullmatch(r"/edit/([-a-z0-9]+)", path):
                    actor = self.actor(db)
                    cid = match[1]
                    try:
                        item = f.submit(db, env.atlas, actor, cid, data)
                    except f.reports.ReportError as err:
                        db.rollback()
                        if err.status != 400:
                            raise
                        return self.reply(
                            400,
                            views.edit(db, env.atlas, actor, cid, env, data, str(err)),
                        )
                    already = data.get("previous", "").startswith(item["id"] + ".")
                    location = "/account?done=" + (
                        "unchanged" if already else "submitted"
                    )
                elif match := re.fullmatch(r"/admin/([a-f0-9]{32})", path):
                    f.need(env.role == "staff", "Administrator access required.", 403)
                    try:
                        f.decide(db, env.atlas, match[1], data)
                    except f.reports.ReportError as err:
                        db.rollback()
                        if err.status != 400:
                            raise
                        return self.reply(
                            400,
                            views.review(db, env.atlas, match[1], env, data, str(err)),
                        )
                    location = "/admin?done=" + data["action"]
                else:
                    raise f.reports.ReportError("Page not found.", 404)
            self.reply(303, "", location=location)
        except f.reports.ReportError as err:
            self.error_page(err)
        except (UnicodeError, ValueError):
            self.reply(400, "Invalid form.", "text/plain")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8874)
    parser.add_argument(
        "--reader-port",
        type=int,
        help="Read an existing demo database and link to its existing workspaces.",
    )
    args = parser.parse_args()
    roles = ("reader", "author", "staff", "example")
    ports = {role: args.port + i for i, role in enumerate(roles)}
    atlas = f.Catalog()
    for cid, revision in atlas.papers:
        views.analysis(atlas, atlas.versions[cid][revision])
    if args.reader_port:
        path = args.data / "elvia.sqlite3"
        if not (args.data / "archive-preview-v1").is_file() or not path.is_file():
            parser.error("Choose an existing local archive preview database.")
        ports["reader"] = args.reader_port
        listeners = {"reader": args.reader_port}
    else:
        path = f.initialize(args.data, atlas)
        listeners = ports
    servers = []
    try:
        for role, port in listeners.items():
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            server.env = SimpleNamespace(
                role=role,
                reader_only=bool(args.reader_port),
                ports=ports,
                db_path=path,
                atlas=atlas,
                csrf=secrets.token_urlsafe(),
            )
            servers.append(server)
        for server in servers[1:]:
            threading.Thread(target=server.serve_forever, daemon=True).start()
        servers[0].serve_forever()
    finally:
        for server in servers:
            server.server_close()


if __name__ == "__main__":
    main()
