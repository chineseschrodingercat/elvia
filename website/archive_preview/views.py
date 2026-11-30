"""Server-rendered reading, author and moderation screens for the local preview."""

from datetime import datetime
from html import escape as e

from elvia.reader_intro import reader_introduction
from elvia.search_pages import assessment, problems, supporting

from . import workflow as f


def case_url(cid, version=""):
    return "/atlas/cases/" + cid + ".html" + ("?version=" + version if version else "")


def url(port, path):
    return f"http://127.0.0.1:{port}{path}"


def link(text, path, cls=""):
    return f'<a href="{e(path)}" class="{e(cls)}">{e(text)}</a>'


def sign(text):
    return f'<span class="sign {e(text.lower().replace(" ", "-"))}">{e(text)}</span>'


def date(value):
    return datetime.fromisoformat(value).strftime("%b %d, %Y").replace(" 0", " ")


def page(title, body, env, *, mode="", science=False, notice=""):
    ports = env.ports
    nav = link("Evidence Atlas", url(ports["reader"], "/browse"))
    if mode == "staff":
        nav += link("Review queue", "/admin")
    else:
        nav += link(
            "My work",
            url(ports.get(env.role, ports["author"]), "/account")
            if env.role in ("author", "example")
            else url(ports["author"], "/account"),
        )
    label = {
        "author": "Author preview",
        "staff": "Admin preview",
        "example": "Author preview",
    }.get(env.role, "Local preview")
    note = f'<p class="notice" role="status">{e(notice)}</p>' if notice else ""
    scripts = ""
    if science:
        scripts = """
<link rel="stylesheet" href="/assets/katex/katex.min.css">
<script defer src="/assets/katex/katex.min.js"></script>
<script defer src="/assets/math.js"></script>
<script defer src="/assets/case-page.js"></script>"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{e(title)} · ELVIA</title>
<link rel="stylesheet" href="/assets/archive.css">{scripts}</head><body>
<a class="skip" href="#content">Skip to content</a><header class="mast"><div>
{link("ELVIA", url(ports["reader"], "/browse"), "wordmark")}
<nav aria-label="Main navigation">{nav}</nav>
</div></header><main id="content">{note}{body}</main>
<footer><span>{e(label)}</span>
{link("Preview menu", url(ports["reader"], "/preview"))}</footer></body></html>"""


def paragraphs(value):
    return "".join(
        "<p>" + e(p).replace("\n", "<br>") + "</p>"
        for p in value.strip().split("\n\n")
        if p.strip()
    )


def reader(db, atlas, cid, requested, env):
    versions = atlas.versions[cid]
    response = f.published(db, cid)
    view, options = f.select_view(versions, bool(response), requested)
    record = versions[max(versions) if view == "author" else int(view[1:])]
    audit = record["audit"]
    real = cid == f.DELIANG
    title = record["source"]["title"]
    venue = f"{audit['venue']} {audit['year']}" if real else "Synthetic example"
    if view == "author":
        rating = response["assessment"]
    elif real:
        rating = assessment(record).replace("_", " ").capitalize()
    else:
        rating = "Major" if view == "v1" else "Minor"
    header = (
        f'<div class="metadata"><span>{e(venue)}</span><span '
        f'class="assessment"><span>ELVIA assessment</span> {sign(rating)}'
        "</span></div>"
    )
    header += (
        f'<h1>{e(title)}</h1><p class="byline">{e(", ".join(audit["authors"]))}</p>'
    )
    if real:
        header += link("Original paper ↗", audit["landing_url"], "paper-source")
    tabs = ""
    if options:
        tabs = (
            '<nav class="versions" aria-label="Case versions"><span>ELVIA '
            "versions</span>"
        )
        for item in options:
            label = "Author revision" if item == "author" else item
            active = ' aria-current="page"' if view == item else ""
            tabs += f'<a href="{case_url(cid, item)}"{active}>{label}</a>'
        tabs += "</nav>"
    if view == "author" and not requested and real:
        tabs += '<script defer src="/assets/evidence-bookmark.js"></script>'
    if view == "author":
        details = (
            f'<p class="attribution">{e(response["author"])} <span>·</span> '
            f"{date(response['decided'])}</p>"
        )
        manuscript = (
            '<p class="manuscript"><span>Manuscript version</span> '
            f"{e(response['version'])}</p>"
        )
        if response["url"]:
            manuscript += link(
                "Read revised manuscript ↗", response["url"], "manuscript-link"
            )
        edited = (
            '<p class="muted small">Edited by ELVIA before publication.</p>'
            if response["edited"]
            else ""
        )
        body = (
            '<section class="reading"><h2>Author statement'
            f"</h2>{details}{manuscript}<div "
            f'class="statement">{paragraphs(response["statement"])}</div>{edited}'
            "</section>"
        )
    elif real:
        note = atlas.notes[record["revision"]]
        intro = reader_introduction(record, note)
        body = (
            '<section class="reading"><h2>ELVIA analysis</h2><p '
            'class="attribution">Independent review pending</p>'
        )
        body += f"<p data-case-prose>{e(intro['text'])}</p>"
        if intro["scope"]:
            body += f"<p data-case-prose>{e(intro['scope'])}</p>"
        body += '<div id="key-findings-title"></div>'
        body += problems(record, note, public=True) + supporting(
            record, atlas.reader, note
        )
        body += (
            link(
                "Download original evidence (.zip)",
                "https://elvia-atlas.org/atlas/evidence/" + cid + ".zip",
                "resource",
            )
            + "</section>"
        )
    else:
        body = (
            '<section class="reading"><h2>ELVIA analysis'
            f"</h2>{paragraphs(audit['summary'])}</section>"
        )
    target = env.ports["author" if real else "example"]
    foot = link(
        "Submit an author revision",
        url(target, "/edit/" + cid),
        "quiet-action",
    )
    return page(
        title,
        header + tabs + body + ("" if response else foot),
        env,
        science=real and view != "author",
    )


def paper_title(atlas, cid):
    records = atlas.versions[cid]
    return records[max(records)]["source"]["title"]


STATUS = {
    "approved": "Published",
    "pending": "Awaiting review",
    "declined": "Changes requested",
    "superseded": "Replaced",
}


def work(db, atlas, actor, env, notice=""):
    items = f.updates.my_work(db, atlas, actor["id"])
    content = "<h1>My work</h1>"
    content += (
        f'<p class="subline">Signed in as {e(actor["name"])} <span>· Demo '
        'account</span></p><h2 class="section-title">My author revisions'
        "</h2>"
    )
    for item in items:
        cid = item["case_id"]
        row = f.private(db, cid, actor["id"])
        content += (
            '<article class="entry"><div '
            f'class="item-status">{sign(STATUS[row["status"]])}</div>'
        )
        content += (
            f"<h3>{link(item['title'], url(env.ports['reader'], case_url(cid)))}</h3>"
        )
        if row["comment"]:
            content += (
                '<aside class="feedback"><strong>Editor’s comment'
                f"</strong>{paragraphs(row['comment'])}</aside>"
            )
        else:
            content += f'<p class="entry-meta">{e(row["version"])}</p>'
        content += link("Edit revision", "/edit/" + cid, "button") + "</article>"
    if not items:
        content += "<p>You have no submissions yet.</p>"
    if actor["id"] == f.EXAMPLE and not f.private(db, f.SINGLE, f.EXAMPLE):
        content += link(
            "Submit a first revision for the calibration example",
            "/edit/" + f.SINGLE,
            "quiet-action",
        )
    return page("My work", content, env, mode="author", notice=notice)


def fields(item, *, link_first=False):
    def val(key):
        return e(item.get(key, ""), quote=True)

    lines = sum(
        max(1, (len(line) + 74) // 75)
        for line in item.get("statement", "").splitlines()
    )
    rows = min(11, max(3, lines))
    version = f"""<div class="field"><label for="version">Manuscript version</label>
<input id="version" name="version" maxlength="80" required
 value="{val("version")}" placeholder="e.g. Revised manuscript, November 2026"></div>"""
    statement = f"""<div class="field"><label for="statement">What changed?</label>
<textarea id="statement" name="statement" rows="{rows}" required
 maxlength="3500">{val("statement")}</textarea></div>"""
    paper_link = f"""<div class="field">
<label for="url">Revised manuscript link <span>Optional</span></label>
<input id="url" name="url" maxlength="1500" type="url"
 value="{val("url")}" placeholder="https://" aria-describedby="link-help">
<small id="link-help">A publisher, preprint, or institutional link.
You can add it later.</small></div>"""
    return version + (paper_link + statement if link_first else statement + paper_link)


def hidden(name, value):
    return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'


def edit(db, atlas, actor, cid, env, data=None, error=""):
    ctx = f.reports.atlas_context(atlas, cid)
    who = f.identity.identity(db, atlas, ctx, actor)
    f.need(
        who["mode"] in ("matched", "verified"),
        "This paper requires a listed author account.",
        403,
    )
    row = f.private(db, cid, actor["id"])
    form = dict(row or {}) | (data or {})
    title = "Edit revision" if row else "Submit an author revision"
    head = (
        link("← My work", "/account", "back")
        + f'<h1>{title}</h1><p class="paper-name">{e(ctx["title"])}</p>'
    )
    if row and row["comment"]:
        head += (
            '<aside class="feedback"><strong>Editor’s comment'
            f"</strong>{paragraphs(row['comment'])}</aside>"
        )
    helptext = (
        "Change the fields you need. Your changes go to ELVIA for review."
        if row
        else "Describe your revision for readers. ELVIA reviews it before publication."
    )
    form_html = f'<p class="subline">{helptext}</p><form method="post">'
    form_html += (
        hidden("csrf", env.csrf)
        + hidden("previous", (data or {}).get("previous", f.token(row)))
        + fields(form, link_first=bool(row))
    )
    if not row:
        checked = " checked" if form.get("consent") == "yes" else ""
        form_html += (
            '<label class="check"><input type="checkbox" name="consent" '
            f'value="yes" required{checked}>I am {e(who["author"])} and agree to '
            "publish this statement under my name.</label>"
        )
    form_html += (
        '<div class="actions"><button type="submit">Submit for review</button>'
        + link("Cancel", "/account")
        + "</div></form>"
    )
    return page(title, head + form_html, env, mode="author", notice=error)


def admin(db, atlas, env, notice=""):
    heading = '<p class="eyebrow">Administration</p><h1>Author revisions</h1>'
    rows = f.updates.queue(db)
    heading += f'<p class="subline">{len(rows)} awaiting review</p>'
    for row in rows:
        heading += (
            f'<article class="entry"><p class="entry-meta">{e(row["author"])} · '
            f"{date(row['created'])}</p><h3>{e(row['title'])}</h3>"
        )
        heading += (
            link("Review submission", "/admin/" + row["id"], "button") + "</article>"
        )
    if not rows:
        heading += '<p class="empty">You’re all caught up.</p>'
    return page("Author revisions", heading, env, mode="staff", notice=notice)


def review(db, atlas, uid, env, data=None, error=""):
    row = next((r for r in f.updates.queue(db) if r["id"] == uid), None)
    f.need(row, "This submission is no longer awaiting review.", 404)
    data = data or {}
    head = link("← Review queue", "/admin", "back") + "<h1>Review submission</h1>"
    head += (
        f'<p class="paper-name">{e(row["title"])}</p><p '
        f'class="subline">{e(row["author"])} · {e(row["email"])}</p>'
    )
    base = f.published(db, row["case_id"])
    overview = "View published revision" if base else "View case"
    head += link(
        overview, url(env.ports["reader"], case_url(row["case_id"])), "paper-source"
    )
    form = "<form method='post'>" + hidden("csrf", env.csrf) + fields(row | data)
    if row["identity_status"] == "pending":
        check = " checked" if data.get("verified") == "yes" else ""
        form += (
            '<label class="check"><input type="checkbox" name="verified" '
            f'value="yes"{check}>I verified the author’s byline and academic '
            "email.</label>"
        )
    form += (
        '<div class="review-decision"><label for="assessment">ELVIA assessment</label>'
    )
    form += (
        '<select name="assessment" id="assessment"><option value="">Select '
        "an assessment</option>"
    )
    selected = data.get("assessment", base["assessment"] if base else "")
    form += "".join(
        f"<option{' selected' if s == selected else ''}>{e(s)}</option>"
        for s in f.ASSESSMENTS
    )
    form += (
        "</select><small>Appears at the top of the published author revision.</small>"
    )
    form += (
        '<div class="field"><label for="comment">Comment to author '
        '<span>Required for a return</span></label><textarea rows="2" '
        'name="comment" id="comment" '
        f'maxlength="2000">{e(data.get("comment", ""))}</textarea>'
        "<small>Visible only in the author’s workspace and the review record."
        "</small></div>"
    )
    form += (
        '<div class="actions"><button name="action" value="approve">Approve '
        '&amp; publish</button><button class="secondary" name="action" '
        'value="return" formnovalidate>Return with comment</button></div>'
        "</div></form>"
    )
    return page("Review submission", head + form, env, mode="staff", notice=error)


def menu(atlas, env, browse=False):
    rows = [
        (
            paper_title(atlas, f.DELIANG),
            url(env.ports["reader"], case_url(f.DELIANG)),
            "NeurIPS 2025",
        ),
        (
            paper_title(atlas, f.MULTI),
            url(env.ports["reader"], case_url(f.MULTI)),
            "Synthetic example · Two analysis versions",
        ),
        (
            paper_title(atlas, f.SINGLE),
            url(env.ports["reader"], case_url(f.SINGLE)),
            "Synthetic example · One analysis version",
        ),
    ]
    if not browse:
        rows = [
            rows[0],
            (
                "My work",
                url(env.ports["author"], "/account"),
                "Author preview · Deliang Wei",
            ),
            (
                "Author revisions",
                url(env.ports["staff"], "/admin"),
                "Administrator preview",
            ),
            (
                "First submission",
                url(env.ports["example"], "/edit/" + f.SINGLE),
                "Example author · Synthetic case",
            ),
            *rows[1:],
        ]
    title = "Evidence Atlas" if browse else "Local preview"
    body = f"<h1>{title}</h1>"
    if not browse:
        body += '<p class="subline">Role previews use local demo accounts.</p>'
    for label, href, desc in rows:
        body += (
            f'<article class="index-entry"><p>{e(desc)}</p><h3>{link(label, href)}'
            "</h3></article>"
        )
    return page(title, body, env)
