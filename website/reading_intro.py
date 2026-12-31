"""Revision-bound introductions for the public website and its static edition."""

import json
import re
from functools import cache
from hashlib import sha256
from html import escape
from pathlib import Path

from elvia.reader_intro import reader_introduction
from website.illustrations import plain_title


@cache
def summaries():
    return json.loads(Path(__file__).with_name("reading-summaries.json").read_bytes())


def introduction(record, note):
    result = reader_introduction(record, note)
    selected = summaries().get(record["case_id"])
    if selected and selected["revision"] == record["revision"]:
        report = json.dumps(note.get("report"), ensure_ascii=False).encode()
        if (
            note.get("revision") != record["revision"]
            or selected["record_sha256"] != note.get("record_sha256")
            or selected["report_sha256"] != sha256(report).hexdigest()
        ):
            raise ValueError("Reading summary source changed: " + record["case_id"])
        result.update(text=selected["summary"], scope="", coverage="report_summary")
    return result


def describe(html, intro, title):
    """Keep the snippet consistent with the visible analysis."""
    text = " ".join(intro["text"].split())
    if intro["coverage"] == "first_finding":
        text = text.removeprefix("The first reported finding concerns ")
    # Prefer a readable title over a truncated TeX formula.
    if "\\" in text or "$" in text or len(text) < 35:
        text = (
            "Analysis of "
            + plain_title(title)
            + ". Read the evidence, assumptions and limits of the check."
        )
    elif len(text) > 230:
        text = text[:228].rsplit(" ", 1)[0] + "…"
    return re.sub(
        r'<meta name="description" content="[^"]*">',
        lambda _: f'<meta name="description" content="{escape(text)}">',
        html,
        count=1,
    )
