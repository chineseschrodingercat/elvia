"""Local archive preview. Reuse the site's byline, ownership and decision checks."""

import importlib
import json
import sys
from pathlib import Path
from uuid import uuid4

from elvia.case_notes import prepare_case_notes
from elvia.math_presentation import prepare_presentation
from elvia.reader import prepare_reader
from elvia.statement_catalog import prepare_statement_notes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "preview" / "server"))
service = importlib.import_module("local_service")
updates = importlib.import_module("author_updates")
reports = importlib.import_module("browser_reports")
identity = importlib.import_module("author_identity")
DELIANG = (
    "neurips2025-0026-learning-cocoercive-conservative-denoisers-via-helmholtz-decomp"
)
MULTI = "synthetic-normalization"
SINGLE = "synthetic-calibration"
AUTHOR = "preview-author"
EXAMPLE = "preview-example-author"
ASSESSMENTS = ("Major", "Minor", "Needs evidence", "No issue found")
FIELDS = ("version", "statement", "url")
need = reports.need


def select_view(numbers, has_author, requested):
    names = [f"v{n}" for n in sorted(set(numbers))]
    if has_author:
        names.append("author")
    current = requested or names[-1]
    need(current in names, "This version is unavailable.", 404)
    return current, names if len(names) > 1 else []


class Catalog:
    def __init__(self):
        self.versions = {}
        self.papers = {}
        collections = {
            "neurips2025": [
                DELIANG,
                "neurips2025-0154-semantic-and-visual-crop-guided-diffusion-models-for-heterogene",
            ],
            "math2025": ["math2025-0003"],
            "icml2025": [
                "icml2025-0006-position-solve-layerwise-linear-models-first-to-understand-neural",
                "icml2025-0152-dynamical-phases-of-short-term-memory-mechanisms-in-rnns",
                "icml2025-0005-position-we-need-responsible-application-driven-rad-ai-research",
            ],
        }
        for collection, cases in collections.items():
            folder = ROOT / "studies" / collection
            catalogs = {}
            for name in (
                "case-notes",
                "reader-catalog",
                "math-notation",
                "statement-presentations",
            ):
                path = folder / (name + ".json")
                catalogs[name] = (
                    json.loads(path.read_bytes()) if path.is_file() else None
                )
            for cid in cases:
                versions = {}
                for path in sorted((folder / "records").glob(cid + ".r*.json")):
                    record = json.loads(path.read_bytes())
                    rev = record["revision"]
                    notes = prepare_case_notes([record], catalog=catalogs["case-notes"])
                    notes = prepare_statement_notes(
                        [record], notes, catalogs["statement-presentations"]
                    )
                    reader = prepare_reader([record], catalogs["reader-catalog"])
                    notation = prepare_presentation(
                        [record], catalog=catalogs["math-notation"]
                    )
                    self.papers[cid, rev] = {
                        "reader": reader.get(cid, {}),
                        "note": notes.get(cid, {}),
                        "notation": notation.get(cid, {}).get("replacements", []),
                    }
                    versions[rev] = record
                if not versions:
                    raise ValueError(f"Missing published preview case {cid}")
                self.versions[cid] = versions
        for cid, title, summaries in [
            (
                MULTI,
                "Normalization of repeated measurements",
                [
                    "The original bound omits the scale factor.",
                    "The corrected bound includes the scale factor. "
                    "The units in the caption still need clarification.",
                ],
            ),
            (
                SINGLE,
                "Calibration of repeated measurements",
                [
                    "The stated calibration interval requires a reference measurement.",
                ],
            ),
        ]:
            self.versions[cid] = {
                i: {
                    "case_id": cid,
                    "revision": i,
                    "source": {"title": title},
                    "audit": {
                        "authors": ["Example Author"],
                        "venue": "Synthetic example",
                        "landing_url": f"https://example.org/{cid}",
                        "summary": summary,
                    },
                }
                for i, summary in enumerate(summaries, 1)
            }
        self.report_catalog = [rows[max(rows)] for rows in self.versions.values()]

    def read(self, path):
        for r in self.report_catalog:
            if path == "cases/" + r["case_id"] + ".context.json":
                return json.dumps({"records": [r]}).encode(), "application/json", {}
        return None


def user(db, uid):
    return dict(db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())


def token(row):
    return row["id"] + "." + row["status"] if row else ""


def private(db, cid, uid):
    row = db.execute(
        """
        SELECT a.*, coalesce(r.comment,'') AS comment FROM author_updates a
        LEFT JOIN preview_reviews r ON r.update_id=a.id WHERE case_id=? AND owner=?
        ORDER BY a.rowid DESC LIMIT 1""",
        (cid, uid),
    ).fetchone()
    return dict(row) if row else None


def published(db, cid):
    row = db.execute(
        """
        SELECT a.id,a.author,a.version,a.statement,a.url,a.decided,r.assessment,r.edited
        FROM author_updates a JOIN preview_reviews r ON r.update_id=a.id
        WHERE a.case_id=? AND a.status='approved' ORDER BY a.edition DESC LIMIT 1""",
        (cid,),
    ).fetchone()
    return dict(row) if row else None


def checked(data, base, *, draft=False):
    result = {}
    for key, limit in zip(FIELDS, (80, 3500, 1500), strict=True):
        result[key] = updates.checked_text(
            {key: data.get(key, base.get(key, ""))}, key, limit
        )
    if draft:
        return result
    need(result["version"], "Enter the manuscript version.")
    need(result["statement"], "Describe the changes to the manuscript.")
    if result["url"]:
        try:
            identity.proof_link({"proof_url": result["url"]})
        except reports.ReportError as err:
            raise reports.ReportError(
                "Enter a full http:// or https:// manuscript link."
            ) from err
    return result


def submit(db, atlas, actor, cid, data):
    last = private(db, cid, actor["id"])
    need(
        data.get("previous", "") == token(last),
        "This submission changed. Open My work to see its latest state.",
        409,
    )
    fields = checked(data, last or {})
    fields.update(
        previous=last["id"] if last else "",
        consent=bool(last) or data.get("consent") == "yes",
    )
    _, item = updates.submit(
        db, atlas, actor, cid, fields, uuid4().hex, service.stamp()
    )
    return item


def decide(db, atlas, update_id, data, *, when=None):
    row = db.execute("SELECT * FROM author_updates WHERE id=?", (update_id,)).fetchone()
    need(row, "Submission unavailable.", 404)
    row = dict(row)
    need(row["status"] == "pending", "This submission has already been reviewed.", 409)
    action = data.get("action")
    need(action in ("approve", "return"), "Choose a review action.")
    fields = checked(data, row, draft=action == "return")
    comment = updates.checked_text(data, "comment", 2000)
    assessment = data.get("assessment", "") if action == "approve" else ""
    if action == "approve":
        need(assessment in ASSESSMENTS, "Select an assessment before publishing.")
    else:
        need(comment, "Write a comment so the author knows what to change.")
    staff = db.execute("SELECT id FROM users WHERE role='maintainer'").fetchone()[0]
    updates.decide(
        db,
        atlas,
        row["id"],
        "approved" if action == "approve" else "declined",
        staff,
        when or service.stamp(),
        data.get("verified") == "yes",
    )
    edited = any(fields[k] != row[k] for k in FIELDS)
    db.execute(
        "INSERT INTO preview_reviews VALUES(?,?,?,?,?)",
        (
            row["id"],
            json.dumps({k: row[k] for k in FIELDS}),
            assessment,
            comment,
            edited,
        ),
    )
    db.execute(
        "UPDATE author_updates SET version=?,statement=?,url=? WHERE id=?",
        (fields["version"], fields["statement"], fields["url"], row["id"]),
    )


def initialize(folder, atlas):
    # This preview accepts only a new directory or its own marked data directory.
    marker = folder / "archive-preview-v1"
    need(
        not (folder / "elvia.sqlite3").exists() or marker.is_file(),
        "Choose an empty preview directory.",
    )
    folder.mkdir(parents=True, exist_ok=True)
    marker.touch()
    path = service.initialize(
        folder, service.generated_password(), seed_demo=False, atlas=atlas
    )
    with service.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS preview_reviews(
            update_id TEXT PRIMARY KEY REFERENCES author_updates(id),
            submitted TEXT NOT NULL,
            assessment TEXT NOT NULL, comment TEXT NOT NULL,
            edited INTEGER NOT NULL)""")
        if db.execute("SELECT 1 FROM users WHERE id=?", (AUTHOR,)).fetchone():
            return path
        for uid, name in [(AUTHOR, "Deliang Wei"), (EXAMPLE, "Example Author")]:
            email = uid + "@example.invalid"
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,?,0,?)",
                (uid, uid, name, "contributor", "disabled", service.stamp()),
            )
            db.execute(
                "INSERT INTO verified_emails VALUES(?,?,?)",
                (uid, email, service.stamp()),
            )
        response = json.loads((HERE / "published_response.json").read_bytes())
        item = submit(
            db, atlas, user(db, AUTHOR), DELIANG, {**response, "consent": "yes"}
        )
        decide(
            db,
            atlas,
            item["id"],
            {
                "action": "approve",
                "verified": "yes",
                "assessment": "No issue found",
            },
            when=response["decided"],
        )
        submit(
            db,
            atlas,
            user(db, EXAMPLE),
            MULTI,
            {
                "version": "Revised manuscript",
                "consent": "yes",
                "statement": (
                    "We corrected the scale factor in the bound "
                    "and added the units to the figure caption."
                ),
            },
        )
    return path
