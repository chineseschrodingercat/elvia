"""Check signed responses against the versioned byline and a verified mailbox."""

import re
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import browser_reports as reports
import author_notices


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS author_identity_checks(
        id TEXT PRIMARY KEY, case_id TEXT NOT NULL, owner TEXT NOT NULL REFERENCES users(id),
        author TEXT NOT NULL, email TEXT NOT NULL, proof_url TEXT NOT NULL,
        update_id TEXT UNIQUE REFERENCES author_updates(id),
        status TEXT NOT NULL CHECK(status IN ('pending','verified','declined','superseded')),
        created TEXT NOT NULL, decided TEXT, moderator TEXT REFERENCES users(id))""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS pending_author_check
        ON author_identity_checks(case_id,owner) WHERE status='pending'""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS verified_byline
        ON author_identity_checks(case_id,author) WHERE status='verified'""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS verified_author_account
        ON author_identity_checks(case_id,owner) WHERE status='verified'""")
    db.execute(
        """CREATE INDEX IF NOT EXISTS author_check_budget ON author_identity_checks(owner,created)"""
    )


def byline(atlas, context):
    record = next(
        (
            r
            for r in reports.atlas_records(atlas)
            if r.get("case_id") == context["case_id"]
            and r.get("revision") == context["revision"]
        ),
        None,
    )
    return (record or {}).get("audit", {}).get("authors", [])


def name_tokens(name):
    value = unicodedata.normalize("NFKD", name.casefold())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", value, re.UNICODE)


def matches(account, name):
    tokens = name_tokens(account)
    listed = name_tokens(name)
    return bool(tokens) and (
        tokens == listed
        or len(listed) > 1
        and (tokens == listed[-1:] + listed[:-1] or tokens == listed[1:] + listed[:1])
    )


def mailbox(db, owner):
    row = db.execute(
        "SELECT email FROM verified_emails WHERE user_id=?", (owner,)
    ).fetchone()
    return row["email"] if row else ""


def identity(db, atlas, context, user):
    cid = context["case_id"]
    names = byline(atlas, context)
    email = mailbox(db, user["id"])
    result = {
        "authors": names,
        "email": email,
        "author": "",
        "proof_url": "",
        "mode": "unmatched",
    }
    if not email:
        return result | {"mode": "no_email"}
    if not names:
        return result | {"mode": "no_byline"}
    existing = db.execute(
        """SELECT * FROM author_identity_checks WHERE case_id=? AND owner=?
        AND status IN ('pending','verified') ORDER BY rowid DESC LIMIT 1""",
        (cid, user["id"]),
    ).fetchone()
    if existing and existing["status"] == "verified":
        valid = existing["author"] in names and existing["email"] == email
        return result | {
            "mode": "verified" if valid else "changed",
            "author": existing["author"],
        }
    if existing and not existing["update_id"]:
        return result | {"mode": "waiting", "author": existing["author"]}
    options = [n for n in names if matches(user["name"], n)]
    if len(options) != 1:
        last = db.execute(
            """SELECT status FROM author_identity_checks WHERE case_id=? AND owner=?
            AND update_id IS NULL ORDER BY rowid DESC LIMIT 1""",
            (cid, user["id"]),
        ).fetchone()
        return result | {"declined": bool(last and last["status"] == "declined")}
    name = options[0]
    taken = db.execute(
        "SELECT 1 FROM author_identity_checks WHERE case_id=? AND author=? AND status='verified'",
        (cid, name),
    ).fetchone()
    return result | {
        "mode": "claimed" if taken else "matched",
        "author": name,
        "proof_url": existing["proof_url"] if existing else "",
    }


def proof_link(data, required=False):
    value = reports.text(data.get("proof_url", ""), 1500, "Identity reference")
    reports.need(
        value or not required,
        "Add an institutional or publisher profile that connects your verified email to your published name.",
    )
    if value:
        try:
            url = urlsplit(value)
            valid = (
                url.scheme in ("http", "https")
                and url.hostname
                and url.username is None
                and url.password is None
                and not re.search(r"[\s\\]", value)
                and (url.port is None or url.port > 0)
            )
        except ValueError:
            valid = False
        reports.need(
            valid, "Enter a full public http:// or https:// identity reference."
        )
    return value


def create(db, check_id, case_id, owner, author, email, proof, update_id, now):
    since = (datetime.fromisoformat(now) - timedelta(days=1)).isoformat(
        timespec="seconds"
    )
    checks = db.execute(
        "SELECT COUNT(DISTINCT case_id) FROM author_identity_checks WHERE owner=? AND created>=? AND case_id<>?",
        (owner, since, case_id),
    ).fetchone()[0]
    reports.need(
        checks < 3,
        "You can request authorship checks for three different papers in 24 hours. Try again later.",
        429,
    )
    attempts = db.execute(
        "SELECT COUNT(*) FROM author_identity_checks WHERE owner=? AND created>=?",
        (owner, since),
    ).fetchone()[0]
    reports.need(
        attempts < 12,
        "Your account has reached today's identity-check limit. Try again later.",
        429,
    )
    db.execute(
        """INSERT INTO author_identity_checks(id,case_id,owner,author,email,proof_url,update_id,status,created)
        VALUES(?,?,?,?,?,?,?,'pending',?)""",
        (check_id, case_id, owner, author, email, proof, update_id, now),
    )


def request_name(db, atlas, user, case_id, data, check_id, now):
    ctx = reports.atlas_context(atlas, case_id)
    state = identity(db, atlas, ctx, user)
    reports.need(
        isinstance(data, dict) and data.get("consent") is True,
        "Confirm that you are the selected author.",
    )
    author = data.get("author")
    reports.need(
        author in state["authors"],
        "Choose your published name from this paper's byline.",
    )
    proof = proof_link(data, True)
    if state["mode"] == "waiting":
        pending = db.execute(
            "SELECT id,author,proof_url FROM author_identity_checks WHERE case_id=? AND owner=? AND status='pending'",
            (case_id, user["id"]),
        ).fetchone()
        reports.need(
            (author, proof) == (pending["author"], pending["proof_url"]),
            "Your name check is already awaiting review.",
            409,
        )
        return 200, {"id": pending["id"]}
    reports.need(
        state["mode"] == "unmatched",
        "A private name check is unavailable for this account and paper.",
        403,
    )
    conflict = db.execute(
        "SELECT 1 FROM author_identity_checks WHERE case_id=? AND author=? AND status='verified'",
        (case_id, author),
    ).fetchone()
    reports.need(
        not conflict,
        "This byline is already linked. Contact ELVIA if an account needs correction.",
        409,
    )
    create(db, check_id, case_id, user["id"], author, state["email"], proof, None, now)
    return 201, {"id": check_id}


def review(db, atlas, row, decision, confirmed, moderator, now):
    reports.need(decision in ("approved", "declined"), "Choose approve or decline.")
    target = "verified" if decision == "approved" else "declined"
    if row["status"] == target:
        return
    reports.need(
        row["status"] == "pending",
        "This identity request has changed. Reload the queue.",
        409,
    )
    reports.need(
        row["owner"] != moderator,
        "Another staff member must review your own authorship request.",
        403,
    )
    if decision == "approved":
        reports.need(
            confirmed is True,
            "Check the published byline and verify the account's email against the paper or an official profile before approving.",
        )
        ctx = reports.atlas_context(atlas, row["case_id"])
        reports.need(
            row["author"] in byline(atlas, ctx)
            and row["email"] == mailbox(db, row["owner"]),
            "The byline or verified email has changed. Review the current records.",
            409,
        )
        bound = db.execute(
            "SELECT 1 FROM author_identity_checks WHERE case_id=? AND status='verified' AND (author=? OR owner=?)",
            (row["case_id"], row["author"], row["owner"]),
        ).fetchone()
        reports.need(
            not bound,
            "This author or account already has a verified link on this paper. Review the existing link.",
            409,
        )
    db.execute(
        "UPDATE author_identity_checks SET status=?,moderator=?,decided=? WHERE id=?",
        (target, moderator, now, row["id"]),
    )


def pending_names(db):
    return [
        dict(r)
        for r in db.execute("""SELECT c.id,c.case_id,c.author,c.email,c.proof_url,c.created,u.name AS account_name
        FROM author_identity_checks c JOIN users u ON u.id=c.owner
        WHERE c.status='pending' AND c.update_id IS NULL ORDER BY c.created,c.rowid LIMIT 50""")
    ]


def decide_name(db, atlas, check_id, data, moderator, now):
    row = db.execute(
        "SELECT * FROM author_identity_checks WHERE id=? AND update_id IS NULL",
        (check_id,),
    ).fetchone()
    reports.need(row, "Name verification request not found.", 404)
    review(
        db, atlas, row, data.get("decision"), data.get("verify_author"), moderator, now
    )
    if data.get("decision")=="approved" and row["status"]=="pending":
        author_notices.name_verification(db,atlas,check_id)
