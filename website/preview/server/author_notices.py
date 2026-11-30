"""Queue transactional notices for a single approved author action."""

import json

import browser_reports as reports


PUBLISHED = "author_update_published"
VERIFIED = "author_name_verified"


def _enqueue(db, target, kind, row, title):
    # The moderation transaction serializes retries and commits the outbox with the decision.
    existing = db.execute(
        "SELECT id FROM events WHERE target=? AND action=?", (target, kind)
    ).fetchone()
    if existing:
        return existing["id"]
    event_id = db.execute(
        "INSERT INTO events(actor,target,action,note,created) VALUES(?,?,?,'',?)",
        (row["moderator"], target, kind, row["decided"]),
    ).lastrowid
    payload = json.dumps(
        {"case_id": row["case_id"], "author": row["author"], "title": title},
        ensure_ascii=False,
    )
    db.execute(
        """INSERT INTO application_notifications(event_id,user_id,recipient,status,note,created)
        VALUES(?,?,?,?,?,?)""",
        (event_id, row["owner"], row["email"], kind, payload, row["decided"]),
    )
    return event_id


def publication(db, update_id):
    row = db.execute(
        """SELECT a.case_id,a.title,a.author,a.owner,a.moderator,a.decided,v.email
        FROM author_updates a JOIN author_identity_checks i
          ON i.case_id=a.case_id AND i.owner=a.owner AND i.author=a.author AND i.status='verified'
        JOIN verified_emails v ON v.user_id=a.owner AND v.email=i.email
        WHERE a.id=? AND a.status='approved'""",
        (update_id,),
    ).fetchone()
    reports.need(row, "This publication has no matching verified recipient.", 409)
    return _enqueue(db, update_id, PUBLISHED, row, row["title"])


def name_verification(db, atlas, check_id):
    row = db.execute(
        """SELECT i.case_id,i.author,i.owner,i.moderator,i.decided,v.email
        FROM author_identity_checks i JOIN verified_emails v ON v.user_id=i.owner AND v.email=i.email
        WHERE i.id=? AND i.update_id IS NULL AND i.status='verified'""",
        (check_id,),
    ).fetchone()
    reports.need(row, "This name check has no matching verified recipient.", 409)
    title = reports.atlas_context(atlas, row["case_id"])["title"]
    return _enqueue(db, check_id, VERIFIED, row, title)
