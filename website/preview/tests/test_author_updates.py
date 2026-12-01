"""Author replies use the existing account and appear only after staff approval."""

import unittest

import test_local_service as helpers
from test_browser_reports import SyntheticAtlas


class AuthorUpdates(unittest.TestCase):
    setUp = helpers.ServiceContract.setUp
    tearDown = helpers.ServiceContract.tearDown

    def test_editorial_return_and_single_latest_approved_revision(self):
        self.server.atlas = SyntheticAtlas()
        member = self.member("Example Author", "author@example.edu")
        api = "/api/author-updates/synthetic-paper"
        data = {
            "version": "v2",
            "statement": "Signed text.",
            "consent": True,
            "previous_status": "",
        }
        code, item = member.call("POST", api, data)
        self.assertEqual(code, 201, item)
        endpoint = "/api/admin/author-updates/" + item["id"]
        self.assertEqual(
            self.admin.call(
                "POST", endpoint, {"decision": "approved", "verify_author": True}
            )[0],
            400,
        )
        self.assertEqual(
            self.admin.call("POST", endpoint, {"decision": "declined"})[0], 400
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                endpoint,
                {"decision": "declined", "comment": "Add a reference."},
            )[0],
            200,
        )
        self.assertEqual(
            member.call("GET", api + "/mine")[1]["latest"]["comment"],
            "Add a reference.",
        )
        self.assertEqual(member.call("GET", api)[1]["updates"], [])
        code, pending = member.call(
            "POST",
            api,
            {
                "consent": True,
                "previous": item["id"],
                "previous_status": "declined",
                "url": "https://example.edu/revised",
            },
        )
        self.assertEqual(code, 201, pending)
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + pending["id"],
                {
                    "decision": "approved",
                    "verify_author": True,
                    "assessment": "No issue found",
                    "statement": "Edited public text.",
                },
            )[0],
            200,
        )
        published = member.call("GET", api)[1]["updates"][0]
        self.assertEqual(published["statement"], "Edited public text.")
        self.assertNotIn("comment", published)
        self.assertEqual(
            member.call("GET", api + "/mine")[1]["latest"]["statement"],
            "Edited public text.",
        )
        with helpers.connect(self.server.db_path) as db:
            import author_editorial

            self.assertEqual(
                author_editorial.public(db, "synthetic-paper")["assessment"],
                "No issue found",
            )
            self.assertEqual(
                db.execute(
                    "SELECT statement FROM author_updates WHERE id=?", (pending["id"],)
                ).fetchone()[0],
                "Signed text.",
            )

    def test_paper_availability_surfaces_approved_author_revision_without_private_fields(
        self,
    ):
        self.server.atlas = SyntheticAtlas()
        member = self.member("Example Author", "author@example.edu")
        public_client = helpers.Client(self.base)
        api = "/api/author-updates/synthetic-paper"
        code, first = member.call(
            "POST",
            api,
            {
                "version": "v3",
                "statement": "Corrected step.",
                "consent": True,
                "previous_status": "",
            },
        )
        self.assertEqual(code, 201, first)
        before = public_client.call("GET", "/api/paper-availability")[1]["papers"][
            "synthetic-paper"
        ]
        self.assertNotIn("author_revision", before)
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + first["id"],
                {
                    "decision": "approved",
                    "verify_author": True,
                    "assessment": "No issue found",
                    "comment": "Private moderator note.",
                },
            )[0],
            200,
        )
        code, pending_edit = member.call(
            "POST",
            api,
            {
                "version": "v4-draft",
                "statement": "Unreviewed draft text.",
                "consent": True,
                "previous": first["id"],
                "previous_status": "approved",
            },
        )
        self.assertEqual(code, 201, pending_edit)
        _, catalog = public_client.call("GET", "/api/paper-availability")
        entry = catalog["papers"]["synthetic-paper"]
        self.assertEqual(
            entry["author_revision"]["assessment"], "No issue found"
        )
        self.assertEqual(entry["author_revision"]["version"], "v3")
        self.assertEqual(entry["author_revision"]["author"], "Example Author")
        self.assertEqual(entry["author_revision"]["edition"], 1)
        for secret in ("owner", "email", "proof_url", "comment", "v4-draft"):
            self.assertNotIn(secret, str(catalog))
        code, pub_cfg = public_client.call("GET", "/api/public-config")
        self.assertEqual(code, 200)
        self.assertEqual(pub_cfg, {"turnstile_sitekey": ""})
        queue = self.admin.call("GET", "/api/admin/author-updates")[1]["pending"]
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["published"]["version"], "v3")
        self.assertEqual(queue[0]["published"]["statement"], "Corrected step.")
        self.assertEqual(queue[0]["published"]["edition"], 1)

    def test_publication_notice_uses_verified_mailbox_and_personal_revision_history(
        self,
    ):
        import application_workflow
        from unittest.mock import patch

        self.server.atlas = SyntheticAtlas()
        member = self.member("Example Author", "author@example.edu")
        other = self.member("Other Member", "other@example.edu")
        path = "/api/author-updates/synthetic-paper"
        data = {
            "statement": "We have revised Theorem 1.",
            "version": "v3",
            "consent": True,
            "email": "other@example.edu",
            "url": "",
        }
        code, first = member.call("POST", path, data)
        self.assertEqual(code, 201, first)
        moderate = "/api/admin/author-updates/" + first["id"]
        for _ in range(2):
            self.assertEqual(
                self.admin.call(
                    "POST",
                    moderate,
                    {
                        "assessment": "Minor",
                        "decision": "approved",
                        "verify_author": True,
                    },
                )[0],
                200,
            )
        with helpers.connect(self.server.db_path) as db:
            notices = db.execute(
                "SELECT recipient,status,sent_at FROM application_notifications"
            ).fetchall()
            self.assertEqual(
                [tuple(row) for row in notices],
                [("author@example.edu", "author_update_published", None)],
            )
        captured = []
        with patch.object(
            self.server.mailer,
            "_send",
            side_effect=lambda msg, to, error: captured.append((msg, to)),
        ):
            self.assertTrue(
                application_workflow.deliver_one(
                    self.server.db_path, self.server.mailer
                )
            )
            self.assertFalse(
                application_workflow.deliver_one(
                    self.server.db_path, self.server.mailer
                )
            )
        message, recipient = captured[0]
        self.assertEqual(recipient, "author@example.edu")
        self.assertIn("published", message["Subject"].lower())
        self.assertIn(
            "Synthetic paper", message.get_body(preferencelist=("plain",)).get_content()
        )
        self.assertIn(
            "https://elvia-atlas.org/contribute.html?view=author-update&case=synthetic-paper",
            message.get_body(preferencelist=("plain",)).get_content(),
        )
        self.assertNotIn("other@example.edu", str(message))
        self.assertEqual(other.call("GET", "/api/me")[1]["author_work"], [])
        self.assertEqual(
            member.call("GET", "/api/me")[1]["author_work"][0]["status"], "approved"
        )
        code, later = member.call(
            "POST",
            path,
            {
                **data,
                "previous": first["id"],
                "url": "https://doi.org/10.1234/synthetic",
            },
        )
        self.assertEqual(code, 201, later)
        self.assertEqual(
            member.call("GET", "/api/me")[1]["author_work"][0]["status"], "pending"
        )
        self.assertEqual(
            [i["status"] for i in member.call("GET", path + "/mine")[1]["history"]],
            ["pending", "approved"],
        )
        self.assertEqual(other.call("GET", path + "/mine")[1]["history"], [])
        self.assertEqual(member.call("GET", path)[1]["updates"][0]["url"], "")
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + later["id"],
                {"assessment": "Minor", "decision": "approved"},
            )[0],
            200,
        )
        self.assertEqual(
            member.call("GET", path)[1]["updates"][0]["url"],
            "https://doi.org/10.1234/synthetic",
        )

    def member(self, name, email):
        client = helpers.Client(self.base)
        code, info = client.call(
            "POST",
            "/api/auth/register",
            {"name": name, "email": email, "password": "Author-test-password-42"},
        )
        self.assertEqual(code, 201, info)
        return client

    def test_only_listed_authors_submit_and_mismatches_use_private_verification(self):
        self.server.atlas = SyntheticAtlas()
        path = "/api/author-updates/synthetic-paper"
        reader = self.member("Different Name", "different@example.edu")
        data = {
            "statement": "A public statement.",
            "version": "",
            "url": "",
            "previous": "",
            "consent": True,
            "author": "Example Author",
        }
        self.assertEqual(reader.call("POST", path, data)[0], 403)
        self.assertEqual(
            reader.call("GET", path + "/mine")[1]["identity"]["mode"], "unmatched"
        )
        self.assertEqual(
            reader.call(
                "POST",
                path + "/identity",
                {
                    "author": "Unlisted Name",
                    "proof_url": "https://example.edu/staff",
                    "consent": True,
                },
            )[0],
            400,
        )
        claim = {
            "author": "Example Author",
            "proof_url": "https://example.edu/different",
            "consent": True,
        }
        self.assertEqual(
            reader.call("POST", path + "/identity", {**claim, "proof_url": ""})[0], 400
        )
        code, receipt = reader.call("POST", path + "/identity", claim)
        self.assertEqual(code, 201, receipt)
        self.assertEqual(
            reader.call("POST", path + "/identity", claim)[1]["id"], receipt["id"]
        )
        self.assertEqual(reader.call("POST", path, data)[0], 403)
        self.assertEqual(helpers.Client(self.base).call("GET", path)[1]["updates"], [])
        endpoint = "/api/admin/author-identity/" + receipt["id"]
        self.assertEqual(
            reader.call(
                "POST",
                endpoint,
                {"assessment": "Minor", "decision": "approved", "verify_author": True},
            )[0],
            403,
        )
        self.assertEqual(
            self.admin.call(
                "POST", endpoint, {"assessment": "Minor", "decision": "approved"}
            )[0],
            400,
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                endpoint,
                {"assessment": "Minor", "decision": "approved", "verify_author": True},
            )[0],
            200,
        )
        self.assertEqual(
            reader.call("GET", path + "/mine")[1]["identity"]["mode"], "verified"
        )
        self.assertEqual(
            reader.call("GET", "/api/me")[1]["author_work"][0]["status"],
            "name_verified",
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                endpoint,
                {"assessment": "Minor", "decision": "approved", "verify_author": True},
            )[0],
            200,
        )
        with helpers.connect(self.server.db_path) as db:
            notices = [
                tuple(x)
                for x in db.execute(
                    "SELECT recipient,status FROM application_notifications"
                )
            ]
        self.assertEqual(notices, [("different@example.edu", "author_name_verified")])
        code, item = reader.call("POST", path, data)
        self.assertEqual(code, 201, item)
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + item["id"],
                {"assessment": "Minor", "decision": "approved"},
            )[0],
            200,
        )
        published = helpers.Client(self.base).call("GET", path)[1]["updates"]
        self.assertEqual(published[0]["author"], "Example Author")
        self.assertNotIn("proof_url", published[0])
        impostor = self.member("Example Author", "another@example.edu")
        self.assertEqual(impostor.call("POST", path, data)[0], 403)
        self.assertEqual(
            impostor.call("GET", path + "/mine")[1]["identity"]["mode"], "claimed"
        )

    def test_legacy_pending_response_requires_resubmission_without_losing_history(self):
        self.server.atlas = SyntheticAtlas()
        member = self.member("Example Author", "author@example.edu")
        path = "/api/author-updates/synthetic-paper"
        with helpers.connect(self.server.db_path) as db:
            owner = db.execute(
                "SELECT id FROM users WHERE login='author@example.edu'"
            ).fetchone()[0]
            db.execute(
                """INSERT INTO author_updates(id,case_id,title,owner,author,statement,version,url,status,created)
                VALUES('au_123','synthetic-paper','Synthetic paper',?,'Example Author','Legacy statement','','','pending','2025-01-01')""",
                (owner,),
            )
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/au_123",
                {"assessment": "Minor", "decision": "approved", "verify_author": True},
            )[0],
            409,
        )
        self.assertIsNone(
            self.admin.call("GET", "/api/admin/author-updates")[1]["pending"][0][
                "identity_status"
            ]
        )
        self.assertTrue(
            member.call("GET", path + "/mine")[1]["latest"]["needs_identity"]
        )
        code, saved = member.call(
            "POST",
            path,
            {"statement": "Legacy statement", "previous": "au_123", "consent": True},
        )
        self.assertEqual(code, 201, saved)
        self.assertNotEqual(saved["id"], "au_123")
        self.assertFalse(
            member.call("GET", path + "/mine")[1]["latest"]["needs_identity"]
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + saved["id"],
                {"assessment": "Minor", "decision": "approved", "verify_author": True},
            )[0],
            200,
        )
        with helpers.connect(self.server.db_path) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status FROM author_updates WHERE id='au_123'"
                ).fetchone()[0],
                "superseded",
            )

    def test_name_matching_and_private_limits(self):
        import author_identity as identities

        self.assertTrue(identities.matches("Wang, Josephine A", "Joséphine A. Wang"))
        self.assertFalse(identities.matches("J Wang", "Joséphine A. Wang"))
        self.assertFalse(identities.matches("Wang", "Joséphine A. Wang"))
        self.server.atlas = SyntheticAtlas()
        member = self.member("Example Author", "author@example.edu")
        path = "/api/author-updates/synthetic-paper"
        self.assertEqual(
            member.call("GET", path + "/mine")[1]["identity"]["mode"], "matched"
        )
        data = {
            "statement": "A revision.",
            "consent": True,
            "identity_source": "profile",
        }
        self.assertEqual(member.call("POST", path, data)[0], 400)
        data["proof_url"] = "https://example.edu/faculty/author"
        self.assertEqual(
            member.call("POST", path, {**data, "author": "Joséphine A. Wang"})[0], 403
        )
        code, item = member.call("POST", path, data)
        self.assertEqual(code, 201, item)
        pending = self.admin.call("GET", "/api/admin/author-updates")[1]["pending"][0]
        self.assertEqual(pending["proof_url"], data["proof_url"])
        self.assertEqual(pending["identity_status"], "pending")
        twin = self.member("Example Author", "second@example.edu")
        signed = twin.call("POST", path, data)[1]
        for expected, current in ((200, item), (409, signed)):
            self.assertEqual(
                self.admin.call(
                    "POST",
                    "/api/admin/author-updates/" + current["id"],
                    {
                        "assessment": "Minor",
                        "decision": "approved",
                        "verify_author": True,
                    },
                )[0],
                expected,
            )
        public = helpers.Client(self.base).call("GET", path)[1]["updates"]
        self.assertEqual(len(public), 1)
        self.assertNotIn("proof_url", public[0])
        with helpers.connect(self.server.db_path) as db:
            owner = db.execute(
                "SELECT id FROM users WHERE login='author@example.edu'"
            ).fetchone()[0]
            for i in range(2):
                identities.create(
                    db,
                    "budget" + str(i),
                    "other" + str(i),
                    owner,
                    "Example Author",
                    "author@example.edu",
                    "",
                    None,
                    "2099-01-01T00:00:00+00:00",
                )
            identities.create(
                db,
                "budget2",
                "other2",
                owner,
                "Example Author",
                "author@example.edu",
                "",
                None,
                "2099-01-01T00:00:00+00:00",
            )
            with self.assertRaisesRegex(Exception, "three different papers"):
                identities.create(
                    db,
                    "budget3",
                    "other3",
                    owner,
                    "Example Author",
                    "author@example.edu",
                    "",
                    None,
                    "2099-01-01T00:00:00+00:00",
                )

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
            member.call(
                "POST", moderate, {"assessment": "Minor", "decision": "approved"}
            )[0],
            403,
        )
        self.assertEqual(
            self.admin.call("GET", "/api/admin/author-updates")[1]["pending"][0][
                "email"
            ],
            "author@example.edu",
        )
        self.assertEqual(
            self.admin.call(
                "POST", moderate, {"assessment": "Minor", "decision": "approved"}
            )[0],
            400,
        )
        for _ in range(2):
            self.assertEqual(
                self.admin.call(
                    "POST",
                    moderate,
                    {
                        "assessment": "Minor",
                        "decision": "approved",
                        "verify_author": True,
                    },
                )[0],
                200,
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
                {"assessment": "Minor", "decision": "approved"},
            )[0],
            409,
        )
        self.assertEqual(
            self.admin.call(
                "POST",
                "/api/admin/author-updates/" + replacement["id"],
                {"assessment": "Minor", "decision": "approved"},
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
                {"decision": "declined", "comment": "Please revise."},
            )[0],
            200,
        )
        self.assertEqual(guest.call("GET", path)[1]["updates"], updates)
