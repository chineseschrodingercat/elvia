"""Moderated, signed author statements displayed alongside a published case."""

import re
from urllib.parse import urlsplit

import browser_reports as reports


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


def latest(db, case_id, owner):
    return db.execute(
        """SELECT id,statement,version,url,status FROM author_updates
        WHERE case_id=? AND owner=? ORDER BY rowid DESC LIMIT 1""",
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


def submit(db, atlas, user, case_id, data, new_id, now):
    context = reports.atlas_context(atlas, case_id)
    reports.need(
        isinstance(data, dict) and data.get("consent") is True,
        "Confirm authorship and permission to publish this statement.",
    )
    statement = checked_text(data, "statement", 3500)
    version = checked_text(data, "version", 80)
    url = checked_text(data, "url", 1500)
    reports.need(statement, "Write a short public response.")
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
        reports.need(valid, "Enter a full http:// or https:// publication link, or leave this field empty.")
    last = latest(db, case_id, user["id"])
    same = last and (last["statement"], last["version"], last["url"]) == (
        statement,
        version,
        url,
    )
    if same and last["status"] in ("pending", "approved"):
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
            user["name"],
            statement,
            version,
            url,
            now,
        ),
    )
    return 201, dict(latest(db, case_id, user["id"]))


def public_rows(db, case_id):
    return [
        dict(r)
        for r in db.execute(
            """SELECT author,statement,version,url,edition,decided
        FROM author_updates WHERE case_id=? AND status='approved' ORDER BY edition DESC""",
            (case_id,),
        )
    ]


def queue(db):
    return [
        dict(r)
        for r in db.execute("""SELECT a.id,a.case_id,a.title,a.author,a.statement,a.version,a.url,
        a.created,u.login AS email FROM author_updates a JOIN users u ON u.id=a.owner
        WHERE a.status='pending' ORDER BY a.created,a.rowid LIMIT 50""")
    ]


def decide(db, update_id, decision, moderator, now):
    reports.need(decision in ("approved", "declined"), "Choose approve or decline.")
    item = db.execute(
        "SELECT status,case_id FROM author_updates WHERE id=?", (update_id,)
    ).fetchone()
    reports.need(item, "The response could not be found.", 404)
    if item["status"] == decision:
        return
    reports.need(
        item["status"] == "pending", "This response has changed. Reload the queue.", 409
    )
    edition = None
    if decision == "approved":
        edition = db.execute(
            "SELECT COALESCE(MAX(edition),0)+1 FROM author_updates WHERE case_id=?",
            (item["case_id"],),
        ).fetchone()[0]
    db.execute(
        "UPDATE author_updates SET status=?,moderator=?,decided=?,edition=? WHERE id=?",
        (decision, moderator, now, edition, update_id),
    )
