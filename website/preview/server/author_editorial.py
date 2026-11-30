"""Store effective editorial decisions separately from the signed submission."""

import browser_reports as reports

ASSESSMENTS = ("Major", "Minor", "Needs evidence", "No issue found")
CASE = (
    "neurips2025-0026-learning-cocoercive-conservative-denoisers-via-helmholtz-decomp"
)


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS author_review_decisions(
        update_id TEXT PRIMARY KEY REFERENCES author_updates(id),
        version TEXT NOT NULL, statement TEXT NOT NULL, url TEXT NOT NULL,
        assessment TEXT NOT NULL, comment TEXT NOT NULL, edited INTEGER NOT NULL)""")
    # The maintainer explicitly assessed Wei's already-published first revision.
    db.execute(
        """INSERT OR IGNORE INTO author_review_decisions
        SELECT id,version,statement,url,'No issue found','',0 FROM author_updates
        WHERE case_id=? AND author='Deliang Wei' AND edition=1 AND status='approved'
        AND julianday(decided)=julianday('2026-11-30T07:13:27Z')""",
        (CASE,),
    )


def public(db, cid):
    row = db.execute(
        """SELECT a.author,coalesce(d.version,a.version) version,
        coalesce(d.statement,a.statement) statement,coalesce(d.url,a.url) url,
        coalesce(d.assessment,'Assessment pending') assessment,coalesce(d.edited,0) edited,
        a.decided,a.edition FROM author_updates a LEFT JOIN author_review_decisions d ON d.update_id=a.id
        WHERE a.case_id=? AND a.status='approved' ORDER BY a.edition DESC LIMIT 1""",
        (cid,),
    ).fetchone()
    return dict(row) if row else None


def public_catalog(db):
    rows = db.execute(
        """SELECT a.case_id,a.author,coalesce(d.version,a.version) version,
        coalesce(d.assessment,'Assessment pending') assessment,a.decided,a.edition
        FROM author_updates a
        JOIN (SELECT case_id,MAX(edition) edition FROM author_updates WHERE status='approved' GROUP BY case_id) latest
          ON latest.case_id=a.case_id AND latest.edition=a.edition
        LEFT JOIN author_review_decisions d ON d.update_id=a.id
        WHERE a.status='approved'"""
    ).fetchall()
    return {
        row["case_id"]: {
            "author": row["author"],
            "version": row["version"],
            "assessment": row["assessment"],
            "decided": row["decided"],
            "edition": row["edition"],
        }
        for row in rows
    }


def review(db, atlas, uid, data, moderator, now):
    import author_updates as updates

    item = db.execute("SELECT * FROM author_updates WHERE id=?", (uid,)).fetchone()
    reports.need(item, "Submission unavailable.", 404)
    decision = data.get("decision")
    reports.need(decision in ("approved", "declined"), "Choose a review action.")
    if item["status"] == decision:
        return
    reports.need(
        item["status"] == "pending", "This submission has already been reviewed.", 409
    )
    rating = data.get("assessment", "") if decision == "approved" else ""
    fields = {
        k: updates.checked_text({k: data.get(k, item[k])}, k, limit)
        for k, limit in (("statement", 3500), ("version", 80), ("url", 1500))
    }
    comment = updates.checked_text(data, "comment", 2000)
    updates.valid_url(fields["url"])
    if decision == "approved":
        reports.need(rating in ASSESSMENTS, "Select an assessment before publishing.")
        reports.need(fields["statement"], "Enter a public statement.")
    else:
        reports.need(comment, "Write a private comment for the author.")
    updates.decide(db, atlas, uid, decision, moderator, now, data.get("verify_author"))
    edited = any(item[k] != v for k, v in fields.items())
    db.execute(
        "INSERT INTO author_review_decisions VALUES(?,?,?,?,?,?,?)",
        (
            uid,
            fields["version"],
            fields["statement"],
            fields["url"],
            rating,
            comment,
            edited,
        ),
    )
