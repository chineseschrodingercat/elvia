"""Author replies use the existing account and appear only after staff approval."""

import unittest

import test_local_service as helpers
from test_browser_reports import SyntheticAtlas


class AuthorUpdates(unittest.TestCase):
    setUp = helpers.ServiceContract.setUp
    tearDown = helpers.ServiceContract.tearDown

    def test_submit_approve_and_add_link_without_a_report(self):
        self.server.atlas = SyntheticAtlas()
        member = helpers.Client(self.base)
        self.assertEqual(
            member.call(
                "POST",
                "/api/auth/register",
                {
                    "email": "author@example.edu",
                    "name": "Example Author",
                    "password": "Author-test-password-42",
                },
            )[0],
            201,
        )
        path = "/api/author-updates/synthetic-paper"
        guest = helpers.Client(self.base)
        data = {
            "statement": "We revised the convergence proof.",
            "version": "v3",
            "url": "",
            "consent": True,
            "previous": "",
        }
        self.assertEqual(guest.call("POST", path, data)[0], 401)
        self.assertEqual(member.call("POST", path, {**data, "consent": False})[0], 400)
        self.assertEqual(
            member.call("POST", path, {**data, "url": "javascript:bad"})[0], 400
        )
        self.assertEqual(
            member.call("POST", path.replace("synthetic-paper", "absent"), data)[0], 404
        )
        code, saved = member.call("POST", path, data)
        self.assertEqual(code, 201, saved)
        self.assertEqual(member.call("POST", path, data)[1]["id"], saved["id"])
        self.assertEqual(guest.call("GET", path)[1]["updates"], [])
        moderate = "/api/admin/author-updates/" + saved["id"]
        self.assertEqual(
            member.call("POST", moderate, {"decision": "approved"})[0], 403
        )
        self.assertEqual(
            self.admin.call("GET", "/api/admin/author-updates")[1]["pending"][0][
                "email"
            ],
            "author@example.edu",
        )
        for _ in range(2):
            self.assertEqual(
                self.admin.call("POST", moderate, {"decision": "approved"})[0], 200
            )
        first = guest.call("GET", path)[1]["updates"][0]
        self.assertEqual(first["edition"], 1)
        self.assertEqual(first["author"], "Example Author")
        self.assertNotIn("email", first)
        self.assertNotIn("owner", first)
        later = {
            **data,
            "previous": saved["id"],
            "url": "https://doi.org/10.1234/synthetic.correction",
        }
        second = member.call("POST", path, later)[1]
        self.assertEqual(guest.call("GET", path)[1]["updates"], [first])
        self.assertEqual(
            member.call("GET", path + "/mine")[1]["latest"]["url"], later["url"]
        )
        replacement = member.call(
            "POST",
            path,
            {
                **later,
                "previous": second["id"],
                "statement": "Our revised proof is public.",
            },
        )[1]
        self.assertEqual(
            member.call("POST", path, {**later, "statement": "Stale edit."})[0], 409
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + second["id"],
                {"decision": "approved"},
            )[0],
            409,
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + replacement["id"],
                {"decision": "approved"},
            )[0],
            200,
        )
        updates = guest.call("GET", path)[1]["updates"]
        self.assertEqual([u["edition"] for u in updates], [2, 1])
        self.assertEqual(updates[0]["url"], later["url"])
        final = member.call(
            "POST",
            path,
            {**data, "previous": replacement["id"], "statement": "Withdrawn proposal."},
        )[1]
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + final["id"],
                {"decision": "declined"},
            )[0],
            200,
        )
        self.assertEqual(guest.call("GET", path)[1]["updates"], updates)
