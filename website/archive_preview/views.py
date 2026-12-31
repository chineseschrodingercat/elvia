"""Server-rendered reading, author and moderation screens for the local preview."""

from datetime import datetime
from functools import cache
from hashlib import sha256
from html import escape as e

from elvia.public_context import context_exports, review_status
from elvia.search_pages import assessment, ordered_problems, problems, supporting
from website.illustrations import figure, load_places, locator
from website.reading_intro import introduction

from . import science
from . import workflow as f


@cache
def asset_url(name):
    digest = sha256((f.HERE / name).read_bytes()).hexdigest()[:16]
    return f"/assets/{name}?v={digest}"


def case_url(cid, version=""):
    return "/atlas/cases/" + cid + ".html" + ("?version=" + version if version else "")


def url(port, path):
    return f"http://127.0.0.1:{port}{path}"


def link(text, path, cls="", *, current=False):
    active = ' aria-current="page"' if current else ""
    return f'<a href="{e(path)}" class="{e(cls)}"{active}>{e(text)}</a>'


def sign(text):
    return f'<span class="sign {e(text.lower().replace(" ", "-"))}">{e(text)}</span>'


def date(value):
    return datetime.fromisoformat(value).strftime("%b %d, %Y").replace(" 0", " ")


def page(
    title, body, env, *, mode="", science=False, notice="", title_math=False, hero=""
):
    math_css = ""
    if title_math:
        stylesheet = (
            env.title_css_url if env.role == "public" else "/assets/katex/katex.min.css"
        )
        math_css = f'<link rel="stylesheet" href="{e(stylesheet)}">'
    if env.role == "public":
        script = (
            f'<script defer src="{asset_url("reading.js")}"></script>'
            if science
            else ""
        )
        work_link = (
            '<a href="/contribute.html?view=maintainer">Manage</a>'
            if getattr(env, "staff", False)
            else '<a href="/contribute.html?view=my-work">My work</a>'
        )
        header = (
            '<header class="mast"><div>'
            '<a class="wordmark" href="/" aria-label="ELVIA Evidence Atlas home">'
            '<span class="wordmark-badge" aria-hidden="true">E</span>'
            '<span class="wordmark-name">ELVIA<span class="wordmark-dot">.</span>'
            '</span><span class="wordmark-sub">Evidence Atlas</span></a>'
            '<nav aria-label="Main navigation">'
            '<a href="/">Home</a><a href="/atlas/">Atlas</a>'
            '<a href="/project.html">Project</a><a href="/#faq">FAQ</a>'
            f'{work_link}<a href="/contact.html">Contact</a></nav>'
            "</div></header>"
        )
        footer = (
            '<footer class="site-footer"><div>'
            '<a class="footer-wordmark" href="/">ELVIA<span>.</span></a>'
            '<nav aria-label="Footer navigation">'
            '<a href="/">Home</a><a href="/atlas/">Atlas</a>'
            '<a href="/contribute.html">Contribute</a>'
            '<a href="/project.html">Project</a>'
            '<a href="/privacy.html">Privacy</a>'
            '<a href="/terms.html">Terms</a>'
            '<a href="/contact.html">Contact</a></nav></div></footer>'
        )
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f"<title>{e(title)}</title>{env.metadata}\n"
            '<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">'
            f'{math_css}<link rel="stylesheet" href="{asset_url("archive.css")}">'
            f"{script}</head>\n"
            f'<body class="paper{" illustrated" if hero else ""}">'
            '<a class="skip" href="#content">Skip to content</a>\n'
            f"{header}\n"
            f'<main id="content">{hero}{body}</main>{footer}</body></html>'
        )
    ports = env.ports
    nav = link(
        "Evidence Atlas",
        url(ports["reader"], "/papers" if mode == "paper" else "/browse"),
    )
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
    scripts = (
        f'<script defer src="{asset_url("reading.js")}"></script>' if science else ""
    )
    body_class = ' class="paper"' if mode == "paper" else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{e(title)} · ELVIA</title>
{math_css}<link rel="stylesheet" href="{asset_url("archive.css")}">
{scripts}</head><body{body_class}>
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


def export_path(record, kind, number=None):
    scope = f"/p{number}" if number is not None else ""
    return f"/paper-text/{record['case_id']}/v{record['revision']}{scope}/{kind}"


def export_links(record, number=None):
    links = (
        (("Cite finding", "analysis-plain"), ("AI context", "ai-full"))
        if number
        else (
            ("Cite analysis", "analysis-plain"),
            ("Cite paper", "original-plain"),
            ("AI context", "ai-full"),
        )
    )
    items = [link(label, export_path(record, mode, number)) for label, mode in links]
    if number is None:
        items.append(
            link(
                "Download report files (.zip)",
                "/atlas/evidence/" + record["case_id"] + ".zip",
            )
        )
    return '<div class="text-links">' + "".join(items) + "</div>"


def analysis(atlas, record):
    paper = atlas.papers[record["case_id"], record["revision"]]
    if "html" in paper:
        return paper["html"]
    note = paper["note"]
    intro = introduction(record, note)
    result = (
        '<section class="reading"><h2>ELVIA analysis</h2><p class="attribution">'
        + e(review_status(record))
        + ' · <a href="https://elvia-atlas.org/project.html#protocol">'
        + "How to read an assessment</a></p>"
    )
    scoped = assessment(record) == "no_issue_found"
    if record["audit"]["outcome"] == "scope_clarification":
        result += "<h3>Scope clarification</h3>"
    result += f"<p data-case-prose>{e(intro['text'])}</p>"
    if intro["scope"]:
        result += f"<p data-case-prose>{e(intro['scope'])}</p>"
    result += (
        '<p class="review-source"><strong>Inspected version</strong> · '
        + e(record["source"]["version"])
        + "</p>"
    )
    if scoped:
        if len(intro["text"]) < 35 or intro["coverage"] == "scope_only":
            raise ValueError("Missing case-specific analysis: " + record["case_id"])
        for quote in note.get("source_quotes", [])[:1]:
            result += (
                '<blockquote class="source-quote">'
                '<p class="scientific-prose" data-case-prose>'
                + e(quote["text"])
                + '</p></blockquote><p class="source-quote-citation">'
                + e(quote["source_identity"] + " · " + quote["locator"])
                + "</p>"
            )
        result += export_links(record) + "</section>"
        paper["html"] = science.typeset(result, paper["notation"])
        return paper["html"]
    narrative = problems(record, note, public=True)
    # These section ends are emitted once per numbered finding by problems().
    end = "</div></details></section>"
    entries = ordered_problems(note.get("problems", []))
    if entries and narrative.count(end) == len(entries):
        for i in range(1, len(entries) + 1):
            long_label = f"Evidence and reasoning for Problem {i}"
            narrative = narrative.replace(
                f"<summary>{long_label}</summary>",
                f'<summary aria-label="{long_label}">Evidence and reasoning</summary>',
            )
        pieces = narrative.split(end)
        narrative = (
            "".join(
                part + export_links(record, num) + end
                for part, (num, _) in zip(pieces[:-1], entries, strict=True)
            )
            + pieces[-1]
        )
    result += '<div id="key-findings-title"></div>' + narrative
    result += (
        supporting(record, paper["reader"], note) + export_links(record) + "</section>"
    )
    paper["html"] = science.typeset(result, paper["notation"])
    return paper["html"]


def paper_export(atlas, cid, revision, number, kind, env):
    paper = atlas.papers.get((cid, revision))
    f.need(paper, "Version unavailable.", 404)
    record = atlas.versions[cid][revision]
    note = paper["note"]
    selected = None
    if number is not None:
        selected = next(
            (
                (i, problem)
                for i, (n, problem) in enumerate(
                    ordered_problems(note.get("problems", [])), 1
                )
                if n == number
            ),
            None,
        )
        f.need(selected, "Finding unavailable.", 404)
    exports = context_exports(
        record,
        paper["reader"],
        "https://elvia-atlas.org/atlas/",
        selected[1] if selected else None,
        number,
        report=note.get("report"),
        review_scope=note.get("review_scope"),
        source_quotes=note.get("source_quotes"),
        display_number=selected[0] if selected else None,
        reading_statements=note.get("problems"),
    )
    f.need(kind in exports, "Export format unavailable.", 404)
    title = "AI context" if kind.startswith("ai-") else "Citation"
    href = case_url(cid, f"v{revision}") + (
        f"#problem-{number}-evidence" if selected else ""
    )
    head = link("← Back to analysis", href, "back") + f"<h1>{title}</h1>"
    prefix = kind.split("-")[0]
    formats = (
        [("Brief", "short"), ("Full", "full")]
        if prefix == "ai"
        else [("Plain text", "plain"), ("BibTeX", "bibtex"), ("RIS", "ris")]
    )
    links = "".join(
        link(
            label,
            export_path(record, prefix + "-" + key, number),
            current=(prefix + "-" + key) == kind,
        )
        for label, key in formats
    )
    return page(
        title,
        head
        + '<nav class="text-links" aria-label="Format">'
        + links
        + "</nav>"
        + f'<pre class="export-text" id="export-text">{e(exports[kind])}</pre>'
        + '<button class="copy-text" type="button" hidden>Copy text</button>'
        + '<span class="copy-result" role="status"></span>'
        + f'<script defer src="{asset_url("copy-text.js")}"></script>',
        env,
        mode="paper",
    )


def papers(atlas, env, db=None):
    body = "<h1>Paper previews</h1>"
    for cid in dict.fromkeys(key[0] for key in atlas.papers):
        versions = atlas.versions[cid]
        revision = max(versions)
        record = versions[revision]
        note = atlas.papers[cid, revision]["note"]
        entries = ordered_problems(note.get("problems", []))
        n = len(entries)
        label = assessment(record).replace("_", " ").capitalize()
        published = f.published(db, cid) if db is not None else None
        if published:
            label = published["assessment"] + " · Author revision"
        elif n:
            noun = "finding" if n == 1 else "findings"
            label += f" · {n} {noun}"
        audit = record["audit"]
        venue = f"{audit['venue']} {audit['year']}"
        heading = science.title_html(
            record["source"]["title"], atlas.papers[cid, revision]["notation"]
        )
        body += (
            f'<article class="index-entry"><p>{e(venue)}'
            f' · {label}</p><h3><a href="{e(case_url(cid))}">{heading}</a></h3>'
        )
        if entries:
            href = case_url(cid, f"v{revision}") + f"#problem-{entries[0][0]}-evidence"
            body += link(
                f"Open Problem 1 in v{revision}" if published else "Open Problem 1",
                href,
                "first-proof",
            )
        body += "</article>"
    return page(
        "Paper previews",
        body,
        env,
        mode="paper",
        title_math='<span class="katex">' in body,
    )


def reader(db, atlas, cid, requested, env):
    versions = atlas.versions[cid]
    public = env.role == "public"
    response = env.publication if public else f.published(db, cid)
    view, options = f.select_view(versions, bool(response), requested)
    record = versions[max(versions) if view == "author" else int(view[1:])]
    audit = record["audit"]
    real = (cid, record["revision"]) in atlas.papers
    title = record["source"]["title"]
    heading = (
        record.get("title_html", e(title))
        if public
        else science.title_html(
            title, atlas.papers.get((cid, record["revision"]), {}).get("notation", [])
        )
    )
    venue = f"{audit['venue']} {audit['year']}" if real else "Synthetic example"
    if view == "author":
        rating = response["assessment"]
    elif real:
        rating = assessment(record).replace("_", " ").capitalize()
    else:
        rating = "Major" if view == "v1" else "Minor"
    impact = (
        f'<span class="assessment"><span>ELVIA assessment</span> {sign(rating)}</span>'
    )
    names = f'<h1>{heading}</h1><p class="byline">{e(", ".join(audit["authors"]))}</p>'
    if public:
        header = (
            f'<p class="metadata"><span>{e(venue)}</span></p>{names}'
            f'<p class="metadata">{impact}</p>'
        )
    else:
        header = f'<div class="metadata"><span>{e(venue)}</span>{impact}</div>' + names
    if view == "author":
        if response["url"]:
            header += link("Revised manuscript ↗", response["url"], "paper-source")
        else:
            header += (
                '<span class="paper-source muted">'
                "Revised manuscript link pending</span>"
            )
    else:
        header_links = []
        if real:
            header_links.append(
                link("Original paper ↗", audit["landing_url"], "paper-source")
            )
        if not response:
            if public:
                header_links.append(
                    link(
                        "Submit an author revision",
                        "/contribute.html?view=author-update&case=" + cid,
                        "paper-source",
                    )
                )
            elif not real or cid == f.DELIANG:
                target = env.ports["author" if real else "example"]
                header_links.append(
                    link(
                        "Submit an author revision",
                        url(target, "/edit/" + cid),
                        "paper-source",
                    )
                )
        if len(header_links) == 1:
            header += header_links[0]
        elif header_links:
            header += '<div class="header-links">' + "".join(header_links) + "</div>"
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
        tabs += f'<script defer src="{asset_url("evidence-bookmark.js")}"></script>'
    if view == "author":
        details = (
            f'<p class="attribution">{e(response["author"])} <span>·</span> '
            f"{date(response['decided'])}</p>"
        )
        manuscript = (
            '<p class="manuscript"><span>Manuscript version</span> '
            f"{e(response['version'])}</p>"
        )
        edited = (
            '<p class="muted small">Edited by ELVIA before publication.</p>'
            if response["edited"]
            else ""
        )
        latest_rev = max(versions)
        context_note = (
            '<aside class="analysis-context">'
            "<p>This author statement responds to ELVIA’s preliminary analysis "
            f"(v{latest_rev}). Independent scientific review remains pending.</p>"
            + link(
                f"Read ELVIA analysis (v{latest_rev}) →",
                case_url(cid, f"v{latest_rev}"),
                "analysis-link",
            )
            + "</aside>"
        )
        body = (
            '<section class="reading"><h2>Author statement'
            f"</h2>{details}{manuscript}<div "
            f'class="statement">{paragraphs(response["statement"])}</div>{edited}'
            f"{context_note}</section>"
        )
    elif real:
        body = analysis(atlas, record)
    else:
        body = (
            '<section class="reading"><h2>ELVIA analysis'
            f"</h2>{paragraphs(audit['summary'])}</section>"
        )
    if public:
        foot = link(
            "Author workspace" if response else "Submit an author revision",
            "/contribute.html?view=author-update&case=" + cid,
            "quiet-action",
        )
        foot += link(
            "Contribute a review", "/participate.html?case=" + cid, "quiet-action"
        )
    else:
        target = env.ports["author" if real else "example"]
        foot = (
            ""
            if response or (real and cid != f.DELIANG)
            else link(
                "Submit an author revision", url(target, "/edit/" + cid), "quiet-action"
            )
        )
    hero = ""
    content = header + tabs + body + foot
    if public:
        hero = (
            f'<div class="case-hero{" long-title" if len(title) > 60 else ""}">'
            f'<div class="case-hero-text">{header}</div>'
            f"{locator(load_places()['positions'].get(cid))}</div>"
        )
        picture = figure(cid, record["revision"]) if view != "author" else ""
        further = getattr(env, "further_reading", "")
        content = f'<div class="case-body">{tabs}{picture}{body}{foot}{further}</div>'
        title = (
            "Author statement on " if view == "author" else "ELVIA analysis of "
        ) + title
    return page(
        title,
        content,
        env,
        science=real and view != "author",
        mode="paper",
        title_math='<span class="katex">' in heading,
        hero=hero,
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
