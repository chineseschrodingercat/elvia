"""The archive reader keeps original scientific material usable on first paint."""

import gzip
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from website.build_archive_reader import build_one

from . import science, views
from . import workflow as flow


class PublishedPapers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = flow.Catalog()

    def test_published_heading_uses_the_atlas_title_notation(self):
        cid = "math2025-0391"
        folder = flow.ROOT / "studies/math2025"
        record = json.loads((folder / "records" / f"{cid}.r1.json").read_bytes())
        catalogs = {
            key: json.loads((folder / f"{key}.json").read_bytes())
            for key in (
                "case-notes",
                "reader-catalog",
                "statement-presentations",
                "math-notation",
            )
        }
        static = SimpleNamespace(read=lambda path: (b"<head></head>",))
        (_, rev, summary, body, _, _), rules = build_one(
            (record, folder, catalogs, static)
        )
        summary = json.loads(gzip.decompress(summary))
        papers = {(cid, rev): {"html": json.loads(gzip.decompress(body))}}
        atlas = SimpleNamespace(versions={cid: {rev: summary}}, papers=papers)
        env = SimpleNamespace(
            role="public",
            publication=None,
            metadata="",
            title_css_url="/assets/title-math.css?v=test",
        )
        html = views.reader(None, atlas, cid, "", env)
        heading = ET.fromstring(
            "<h1>" + html.split("<h1>")[1].split("</h1>")[0] + "</h1>"
        )
        power = heading.find(".//{*}msup")
        self.assertIsNotNone(power)
        self.assertEqual("".join(power[1].itertext()), "p,q")
        self.assertEqual(heading.findtext(".//{*}annotation"), r"\mathbb{H}^{p,q}")
        self.assertIsNotNone(heading.find('.//span[@class="katex-html"]'))
        self.assertTrue(
            any(
                "mathbb" in node.get("class", "").split()
                for node in heading.iter("span")
            )
        )
        self.assertIn(env.title_css_url, html)
        self.assertTrue(rules)
        self.assertNotIn(" style=", summary["title_html"])
        for node in heading.iter():
            if "data-katex-layout" in node.attrib:
                self.assertIn(node.get("data-katex-layout"), rules)
        self.assertIn("-Convex Cocompactness", "".join(heading.itertext()))
        self.assertEqual(summary["source"]["title"], record["source"]["title"])

    def test_plain_title_with_currency_and_markup_is_literal_text(self):
        self.assertEqual(
            science.title_html("Earn $1 Million <A&B>", []),
            "Earn $1 Million &lt;A&amp;B&gt;",
        )

    def test_three_collections_with_version_bound_problems(self):
        self.assertGreaterEqual(len(self.atlas.papers), 4)
        for cid, count in [(flow.DELIANG, 4), ("math2025-0003", 3)]:
            paper = self.atlas.papers[cid, 1]
            self.assertEqual(paper["note"]["revision"], 1)
            self.assertEqual(len(paper["note"]["problems"]), count)
            self.assertEqual(paper["reader"]["revision"], 1)

    def test_no_issue_has_analysis_and_report(self):
        cid = next(
            k
            for k, v in self.atlas.versions.items()
            if v[1]["audit"].get("outcome") == "no_issue_found"
        )
        html = views.analysis(self.atlas, self.atlas.versions[cid][1])
        self.assertNotIn("No findings to report.", html)
        self.assertIn("Inspected version", html)
        self.assertNotIn("<details", html)
        self.assertNotIn("<p data-case-prose>.</p>", html)
        self.assertIn("Download report files", html)
        self.assertIn("Independent review pending", html)

    def test_rendered_math_and_bookmarks_without_a_client_typesetter(self):
        cid = flow.DELIANG
        record = self.atlas.versions[cid][1]
        result = views.analysis(self.atlas, record)
        self.assertIn("<math", result)
        self.assertIn('id="problem-2-evidence"', result)
        self.assertEqual(result.count('class="case-problem"'), 4)
        self.assertNotIn("katex.min.js", result)

    def test_article_directory_lists_published_records_only(self):
        env = SimpleNamespace(role="reader", ports={"reader": 8874, "author": 8875})
        with TemporaryDirectory() as directory_path:
            path = flow.initialize(Path(directory_path), self.atlas)
            with flow.service.connect(path) as db:
                directory = views.papers(self.atlas, env, db)
        self.assertIn("No issue found · Author revision", directory)
        self.assertIn("Open Problem 1 in v1", directory)
        self.assertIn("Complete classification of global solutions", directory)
        self.assertIn("Histopathology", directory)
        self.assertNotIn("synthetic-", directory)

    def test_manuscript_link_tracks_the_displayed_and_approved_version(self):
        cid = flow.DELIANG
        env = SimpleNamespace(role="reader", ports={"reader": 8874, "author": 8875})
        original = self.atlas.versions[cid][1]["audit"]["landing_url"]
        revised = "https://journals.example.edu/revised-paper"
        with TemporaryDirectory() as folder:
            path = flow.initialize(Path(folder), self.atlas)
            with flow.service.connect(path) as db:

                def render(version=""):
                    return views.reader(db, self.atlas, cid, version, env)

                user = flow.user(db, flow.AUTHOR)
                previous = flow.private(db, cid, flow.AUTHOR)
                request = flow.submit(
                    db,
                    self.atlas,
                    user,
                    cid,
                    {
                        "url": revised,
                        "previous": flow.token(previous),
                    },
                )
                for version in ("", "author"):
                    html = render(version)
                    self.assertIn("Revised manuscript link pending</span>", html)
                    self.assertNotIn(original, html)
                    self.assertNotIn(revised, html)
                flow.decide(
                    db,
                    self.atlas,
                    request["id"],
                    {
                        "action": "approve",
                        "assessment": "No issue found",
                    },
                )
                flow.submit(
                    db,
                    self.atlas,
                    user,
                    cid,
                    {
                        "url": "https://example.edu/unreviewed",
                        "previous": flow.token(flow.private(db, cid, flow.AUTHOR)),
                    },
                )
                for version in ("", "author"):
                    html = render(version)
                    self.assertIn(revised, html.split('<nav class="versions"')[0])
                    self.assertEqual(html.count(revised), 1)
                    self.assertNotIn("unreviewed", html)
                    self.assertNotIn(original, html)
                    self.assertNotIn("link pending", html)
                v1_header = render("v1").split('<nav class="versions"')[0]
                self.assertIn(original, v1_header)
                self.assertNotIn(revised, v1_header)

    def test_unresponded_public_case_surfaces_author_revision_action_above_findings(
        self,
    ):
        cid = "math2025-0003"
        env = SimpleNamespace(
            role="public",
            publication=None,
            metadata="",
            title_css_url="/atlas/vendor/katex/katex.min.css",
        )
        html = views.reader(None, self.atlas, cid, "", env)
        header_area = html.split('<section class="reading">')[0]
        self.assertIn(
            f'href="/contribute.html?view=author-update&amp;case={cid}"', header_area
        )
        self.assertIn("Submit an author revision", header_area)

    def test_public_shell_navigation_relative_bundle_and_export_current_state(self):
        cid = flow.DELIANG
        public_env = SimpleNamespace(
            role="public",
            publication={
                "author": "Deliang Wei",
                "version": "v3",
                "statement": "Revised proof.",
                "url": "",
                "assessment": "No issue found",
                "edited": 0,
                "decided": "2026-11-30T07:13:27Z",
            },
            metadata="",
            title_css_url="/atlas/vendor/katex/katex.min.css",
            staff=False,
        )
        author_html = views.reader(None, self.atlas, cid, "", public_env)
        mast = author_html.split("</header>")[0]
        for target in (
            'href="/"',
            'href="/atlas/"',
            'href="/project.html"',
            'href="/#faq"',
            'href="/contact.html"',
        ):
            self.assertIn(target, mast)
        self.assertNotIn(">Contribute<", mast)
        self.assertIn('href="/contribute.html?view=my-work">My work</a>', mast)
        self.assertIn("Read ELVIA analysis (v1)", author_html)
        self.assertIn(f'href="/atlas/cases/{cid}.html?version=v1"', author_html)

        staff_env = SimpleNamespace(**(public_env.__dict__ | {"staff": True}))
        staff_html = views.reader(None, self.atlas, cid, "v1", staff_env)
        self.assertIn(
            'href="/contribute.html?view=maintainer">Manage</a>',
            staff_html.split("</header>")[0],
        )
        self.assertIn(f'href="/atlas/evidence/{cid}.zip"', staff_html)
        self.assertNotIn("https://elvia-atlas.org/atlas/evidence/", staff_html)

        export_html = views.paper_export(
            self.atlas, cid, 1, None, "ai-full", public_env
        )
        self.assertIn(
            'href="/paper-text/'
            + cid
            + '/v1/ai-full" class="" aria-current="page">Full</a>',
            export_html,
        )

    def test_archive_delivery_serves_reader_fonts(self):
        from website.archive_delivery import ASSETS, asset

        for font_name in (
            "SourceSerif4Variable-Roman.otf.woff2",
            "SourceSans3VF-Upright.otf.woff2",
        ):
            self.assertEqual(ASSETS.get(font_name), "font/woff2")
            self.assertTrue(asset(font_name, False).startswith(b"wOF2"))
