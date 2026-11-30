"""Archive link and moderation regression checks against an isolated database."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import workflow as flow


class ArchiveTests(unittest.TestCase):
    def test_historical_proofs_belong_to_the_original_revision(self):
        atlas = flow.Catalog()
        note = atlas.papers[flow.DELIANG, 1]["note"]
        self.assertEqual(note["revision"], 1)
        self.assertEqual(len(note["problems"]), 4)
        self.assertIn("exact two-cycle", str(note["problems"]))

    def test_version_selection(self):
        self.assertEqual(flow.select_view([1], False, ""), ("v1", []))
        self.assertEqual(flow.select_view([2, 1], False, ""), ("v2", ["v1", "v2"]))
        self.assertEqual(
            flow.select_view([2, 1], True, ""), ("author", ["v1", "v2", "author"])
        )
        self.assertEqual(flow.select_view([1], True, "v1")[0], "v1")
        with self.assertRaises(ValueError):
            flow.select_view([1], False, "v2")

    def test_second_approval_replaces_single_public_view(self):
        with TemporaryDirectory() as folder:
            atlas = flow.Catalog()
            path = flow.initialize(Path(folder), atlas)
            with flow.service.connect(path) as db:
                db.execute("BEGIN IMMEDIATE")
                live = flow.published(db, flow.DELIANG)
                user = flow.user(db, flow.AUTHOR)
                changed = {
                    "url": "https://example.edu/paper",
                    "previous": live["id"] + ".approved",
                }
                pending = flow.submit(db, atlas, user, flow.DELIANG, changed)
                self.assertEqual(flow.published(db, flow.DELIANG)["url"], "")
                flow.decide(
                    db,
                    atlas,
                    pending["id"],
                    {"action": "return", "comment": "Please check the link."},
                )
                self.assertEqual(flow.published(db, flow.DELIANG)["id"], live["id"])
                self.assertEqual(
                    flow.private(db, flow.DELIANG, flow.AUTHOR)["comment"],
                    "Please check the link.",
                )
                last = flow.submit(
                    db,
                    atlas,
                    user,
                    flow.DELIANG,
                    {"previous": pending["id"] + ".declined"},
                )
                flow.decide(
                    db,
                    atlas,
                    last["id"],
                    {
                        "action": "approve",
                        "assessment": "Minor",
                        "statement": "Edited response.",
                    },
                )
                result = flow.published(db, flow.DELIANG)
                self.assertEqual(result["url"], changed["url"])
                self.assertEqual(result["statement"], "Edited response.")
                self.assertEqual(result["assessment"], "Minor")
                self.assertTrue(result["edited"])
                original = db.execute(
                    "SELECT submitted FROM preview_reviews WHERE update_id=?",
                    (last["id"],),
                ).fetchone()
                self.assertEqual(
                    json.loads(original[0])["statement"], live["statement"]
                )
                with self.assertRaisesRegex(ValueError, "changed"):
                    flow.submit(db, atlas, user, flow.DELIANG, changed)
                self.assertNotIn("comment", result)
                self.assertEqual(
                    flow.private(db, flow.DELIANG, flow.AUTHOR)["statement"],
                    "Edited response.",
                )


if __name__ == "__main__":
    unittest.main()
