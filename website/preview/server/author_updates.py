"""Moderated, signed author statements displayed alongside a published case."""

import re
import author_editorial
import author_notices
from urllib.parse import urlsplit

import browser_reports as reports
import author_identity as identities


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS author_updates(
        id TEXT PRIMARY KEY, case_id TEXT NOT NULL, title TEXT NOT NULL,
        owner TEXT NOT NULL REFERENCES users(id), author TEXT NOT NULL,
        statement TEXT NOT NULL, version TEXT NOT NULL, url TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','approved','declined','superseded')),
        created TEXT NOT NULL, decided TEXT, moderator TEXT REFERENCES users(id),
        edition INTEGER, UNIQUE(case_id,edition))""")
    db.execute(
        "CREATE INDEX IF NOT EXISTS author_update_owner ON author_updates(case_id,owner,created)"
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS author_update_queue ON author_updates(status,created)"
    )
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS author_update_pending
        ON author_updates(case_id,owner) WHERE status='pending'""")

    identities.migrate(db)
    author_editorial.migrate(db)


def latest(db, case_id, owner):
    return db.execute(
        """SELECT a.id,a.author,coalesce(d.statement,a.statement) statement,
        coalesce(d.version,a.version) version,coalesce(d.url,a.url) url,a.status,
        coalesce(d.comment,'') comment FROM author_updates a
        LEFT JOIN author_review_decisions d ON a.id=d.update_id
        WHERE a.case_id=? AND a.owner=? ORDER BY a.rowid DESC LIMIT 1""",
        (case_id, owner),
    ).fetchone()


def checked_text(data, key, limit):
    value = data.get(key, "")
    reports.need(
        isinstance(value, str) and len(value) <= limit,
        f"Check the {key} field (up to {limit} characters).",
    )
    reports.need(
        not any(ord(c) < 32 and c not in "\n\r\t" for c in value),
        f"Remove control characters from {key}.",
    )
    return value.strip()


def valid_url(url):
    if url:
        try:
            parts = urlsplit(url)
            valid = (
                parts.scheme in ("http", "https")
                and parts.hostname
                and parts.username is None
                and parts.password is None
                and not re.search(r"[\s\\]", url)
                and (parts.port is None or parts.port > 0)
            )
        except ValueError:
            valid = False
        reports.need(
            valid,
            "Enter a full http:// or https:// publication link, or leave this field empty.",
        )


def submit(db, atlas, user, case_id, data, new_id, now):
    context = reports.atlas_context(atlas, case_id)
    reports.need(
        isinstance(data, dict) and data.get("consent") is True,
        "Confirm authorship and permission to publish this statement.",
    )
    last = latest(db, case_id, user["id"])
    if "previous_status" in data:
        reports.need(
            data["previous_status"] == (last["status"] if last else ""),
            "Your submission changed. Reopen the form before editing.",
            409,
        )
    if last and data.get("previous") == last["id"]:
        data = {**{k: last[k] for k in ("statement", "version", "url")}, **data}
    statement = checked_text(data, "statement", 3500)
    version = checked_text(data, "version", 80)
    if "previous_status" in data and not last:
        reports.need(version, "Enter the manuscript version.")
    url = checked_text(data, "url", 1500)
    reports.need(statement, "Write a short public response.")
    valid_url(url)
    who = identities.identity(db, atlas, context, user)
    reports.need(
        who["mode"] in ("matched", "verified"),
        "Only a listed author can submit a signed update. Use the name-verification option on this paper's form if your name differs.",
        403,
    )
    reports.need(
        data.get("author", who["author"]) == who["author"],
        "The signed byline must belong to your own account.",
        403,
    )
    proof = (
        identities.proof_link(data, required=data.get("identity_source") == "profile")
        if who["mode"] == "matched"
        else ""
    )
    pending = db.execute(
        "SELECT * FROM author_identity_checks WHERE case_id=? AND owner=? AND status='pending'",
        (case_id, user["id"]),
    ).fetchone()
    same = last and (last["statement"], last["version"], last["url"]) == (
        statement,
        version,
        url,
    )
    same_identity = (
        last
        and last["author"] == who["author"]
        and (
            who["mode"] == "verified"
            or (
                pending
                and pending["update_id"] == last["id"]
                and pending["proof_url"] == proof
            )
        )
    )
    if same and same_identity and last["status"] in ("pending", "approved"):
        return 200, dict(last)
    reports.need(
        data.get("previous", "") == (last["id"] if last else ""),
        "Your response changed in another tab. Reload before submitting.",
        409,
    )
    if last and last["status"] == "pending":
        db.execute(
            "UPDATE author_updates SET status='superseded' WHERE id=?", (last["id"],)
        )
    db.execute(
        """INSERT INTO author_updates(id,case_id,title,owner,author,statement,version,url,status,created)
        VALUES(?,?,?,?,?,?,?,?,'pending',?)""",
        (
            new_id,
            case_id,
            context["title"],
            user["id"],
            who["author"],
            statement,
            version,
            url,
            now,
        ),
    )
    if pending:
        db.execute(
            "UPDATE author_identity_checks SET status='superseded' WHERE id=?",
            (pending["id"],),
        )
    if who["mode"] == "matched":
        identities.create(
            db,
            "id_" + new_id,
            case_id,
            user["id"],
            who["author"],
            who["email"],
            proof,
            new_id,
            now,
        )
    return 201, dict(latest(db, case_id, user["id"]))


def history(db, case_id, owner):
    return [
        dict(row)
        for row in db.execute(
            """SELECT a.status,coalesce(d.statement,a.statement) statement,coalesce(d.version,a.version) version,
        coalesce(d.url,a.url) url,a.edition,a.created,a.decided,coalesce(d.comment,'') comment
        FROM author_updates a LEFT JOIN author_review_decisions d ON d.update_id=a.id
        WHERE a.case_id=? AND a.owner=? ORDER BY a.rowid DESC""",
            (case_id, owner),
        )
    ]


def my_work(db, atlas, owner):
    rows = db.execute(
        """SELECT a.case_id,a.title,a.status,a.edition,coalesce(d.version,a.version) version,COALESCE(a.decided,a.created) AS updated
        FROM author_updates a LEFT JOIN author_review_decisions d ON d.update_id=a.id JOIN (SELECT MAX(rowid) AS last FROM author_updates WHERE owner=? GROUP BY case_id) recent
        ON recent.last=a.rowid""",
        (owner,),
    ).fetchall()
    cases = {row["case_id"]: dict(row) for row in rows}
    checks = db.execute(
        """SELECT c.case_id,c.status,COALESCE(c.decided,c.created) AS updated
        FROM author_identity_checks c JOIN (SELECT MAX(rowid) AS last FROM author_identity_checks
        WHERE owner=? AND update_id IS NULL GROUP BY case_id) recent ON recent.last=c.rowid""",
        (owner,),
    )
    for row in checks:
        case_id = row["case_id"]
        if case_id not in cases:
            try:
                title = reports.atlas_context(atlas, case_id)["title"]
            except reports.ReportError:
                title = case_id
            cases[case_id] = {
                "case_id": case_id,
                "title": title,
                "updated": row["updated"],
                "status": "name_" + row["status"],
            }
    return sorted(cases.values(), key=lambda r: r["updated"], reverse=True)


def public_rows(db, case_id):
    return [
        dict(r)
        for r in db.execute(
            """SELECT a.author,coalesce(d.statement,a.statement) statement,
        coalesce(d.version,a.version) version,coalesce(d.url,a.url) url,a.edition,a.decided
        FROM author_updates a LEFT JOIN author_review_decisions d ON d.update_id=a.id
        WHERE a.case_id=? AND a.status='approved' ORDER BY a.edition DESC""",
            (case_id,),
        )
    ]


def queue(db):
    return [
        dict(r)
        for r in db.execute("""SELECT a.id,a.case_id,a.title,a.author,a.statement,a.version,a.url,
        a.created,u.name AS account_name, v.email,
        c.proof_url,c.status AS identity_status
        FROM author_updates a JOIN users u ON u.id=a.owner
        LEFT JOIN verified_emails v ON v.user_id=a.owner
        LEFT JOIN author_identity_checks c ON c.owner=a.owner AND c.case_id=a.case_id
            AND c.author=a.author AND c.email=v.email AND (c.status='verified' OR (c.update_id=a.id AND c.status='pending'))
        WHERE a.status='pending' ORDER BY a.created,a.rowid LIMIT 50""")
    ]


def decide(db, atlas, update_id, decision, moderator, now, confirmed):
    reports.need(decision in ("approved", "declined"), "Choose approve or decline.")
    item = db.execute(
        "SELECT status,case_id,owner,author FROM author_updates WHERE id=?",
        (update_id,),
    ).fetchone()
    reports.need(item, "The response could not be found.", 404)
    if item["status"] == decision:
        return
    reports.need(
        item["status"] == "pending", "This response has changed. Reload the queue.", 409
    )
    reports.need(
        item["owner"] != moderator,
        "Another staff member must review your own response.",
        403,
    )
    check = db.execute(
        "SELECT * FROM author_identity_checks WHERE update_id=? AND status='pending'",
        (update_id,),
    ).fetchone()
    if check:
        identities.review(db, atlas, check, decision, confirmed, moderator, now)
    edition = None
    if decision == "approved":
        ctx = reports.atlas_context(atlas, item["case_id"])
        verified = db.execute(
            "SELECT 1 FROM author_identity_checks WHERE case_id=? AND owner=? AND author=? AND email=? AND status='verified'",
            (
                item["case_id"],
                item["owner"],
                item["author"],
                identities.mailbox(db, item["owner"]),
            ),
        ).fetchone()
        reports.need(
            verified and item["author"] in identities.byline(atlas, ctx),
            "The author's identity has not been checked for this byline. The author can resubmit through the case form.",
            409,
        )
        edition = db.execute(
            "SELECT COALESCE(MAX(edition),0)+1 FROM author_updates WHERE case_id=?",
            (item["case_id"],),
        ).fetchone()[0]
    db.execute(
        "UPDATE author_updates SET status=?,moderator=?,decided=?,edition=? WHERE id=?",
        (decision, moderator, now, edition, update_id),
    )
    if decision == "approved":
        author_notices.publication(db, update_id)
