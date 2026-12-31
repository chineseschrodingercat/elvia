"""Visible, script-free paths between the public Atlas and its analyses."""

import re
import unicodedata
from collections import Counter, defaultdict
from html import escape
from itertools import groupby
from math import log

from website.illustrations import plain_title

ORIGIN = "https://elvia-atlas.org"
COLLECTIONS = {
    "math2025": "Math 2025",
    "icml2025": "ICML 2025",
    "neurips2025": "NeurIPS 2025",
}
# Significant public release, not build time. Advance only for affected content.
READING_RELEASE = "2026-12-31"


def last_modified(record):
    created = record["created_at"]
    return created if created[:10] >= READING_RELEASE else READING_RELEASE


def article_link(record):
    title = plain_title(record["source"]["title"])
    return (
        f'<a href="/atlas/cases/{escape(record["case_id"])}.html">{escape(title)}</a>'
    )


def sort_key(record):
    title = plain_title(record["source"]["title"]).casefold()
    title = unicodedata.normalize("NFKD", title).lstrip(" ’‘'“”\"([")
    letter = title[:1].upper()
    return (letter if re.fullmatch("[A-Z]", letter) else "#", title, record["case_id"])


def collection_link(key):
    return f'<a href="/atlas/{key}.html">{COLLECTIONS[key]}</a>'


def directories(output, records):
    """A stable alphabetical index per published collection, with fragment jumps."""
    urls = []
    for key, label in COLLECTIONS.items():
        group = sorted(
            (r for r in records if r["case_id"].startswith(key + "-")), key=sort_key
        )
        if not group:
            continue
        url = f"{ORIGIN}/atlas/{key}.html"
        letters, sections = [], []
        for letter, items in groupby(group, lambda r: sort_key(r)[0]):
            anchor = "letter-" + ("other" if letter == "#" else letter)
            letters.append(f'<a href="#{anchor}">{letter}</a>')
            lines = []
            for record in items:
                audit = record["audit"]
                authors = audit["authors"]
                byline = ", ".join(authors[:3]) + (
                    " et al." if len(authors) > 3 else ""
                )
                lines.append(
                    f"<li>{article_link(record)}<span>{escape(byline)}"
                    f" · {escape(audit['venue'])}</span></li>"
                )
            sections.append(
                f'<section id="{anchor}"><h2>{letter}</h2><ul>{"".join(lines)}</ul>'
                '<a href="#letters">Back to A–Z ↑</a></section>'
            )
        other = " ".join(
            collection_link(k)
            for k in COLLECTIONS
            if k != key and any(r["case_id"].startswith(k + "-") for r in records)
        )
        description = (
            f"Browse {len(group)} {label} papers by title and author. "
            "Read each preliminary analysis, its evidence and the scope of the check."
        )
        page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{label} paper analyses A–Z · ELVIA Evidence Atlas</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{url}">
<link rel="stylesheet" href="/atlas/atlas.css?v=directory-1">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml"></head>
<body class="directory"><a class="skip" href="#letters">Skip to titles</a>
<header class="masthead"><div class="masthead-inner">
<a class="brand" href="/">ELVIA.</a>
<nav aria-label="Main navigation"><a href="/atlas/">Search Atlas</a>
<a href="/project.html">Methodology</a></nav></div></header>
<main class="collection-context"><h1>{label} paper analyses</h1>
<p>{len(group)} selected papers · Independent review pending</p>
<nav class="browse-links" aria-label="Other collections">{other}</nav>
<nav id="letters" aria-label="Jump to title">{" ".join(letters)}</nav>
{"".join(sections)}</main></body></html>"""
        (output / f"{key}.html").write_text(page, "utf-8")
        urls.append(url)
    return urls


def related_links(records):
    """Match uncommon words from paper titles only, without making citation claims."""
    titles = {}
    postings = defaultdict(set)
    freq = Counter()
    for r in records:
        cid = r["case_id"]
        words = set(
            re.findall(r"[a-z][a-z0-9]{3,}", plain_title(r["source"]["title"]).lower())
        )
        words -= set(
            "from with using without through towards under beyond over between "
            "their some more than into based framework approach study position "
            "improving efficient robust method methods model models learning "
            "optimal applications general simple first high".split()
        )
        titles[cid] = (r, words)
        freq.update(words)
    weights = {
        word: log(1 + len(titles) / count) ** 2
        for word, count in freq.items()
        if 1 < count <= max(3, len(titles) * 0.04)
    }
    for cid, (_, words) in titles.items():
        for word in words & weights.keys():
            postings[word].add(cid)
    result = {}
    for cid, (_, words) in titles.items():
        scores = Counter()
        for word in sorted(words & weights.keys()):
            for other in postings[word] - {cid}:
                shared = words & titles[other][1] & weights.keys()
                math = cid.startswith("math2025-")
                if math != other.startswith("math2025-"):
                    continue
                if len(shared) >= 3 or (
                    len(shared) == 2 and min(freq[w] for w in shared) <= 10
                ):
                    scores[other] += weights[word]
        neighbors = sorted(scores, key=lambda other: (-scores[other], other))[:3]
        group = cid.partition("-")[0]
        if group not in COLLECTIONS:
            continue
        links = ""
        if neighbors:
            items = "".join(f"<li>{article_link(titles[x][0])}</li>" for x in neighbors)
            links = f"<h2>Related titles</h2><ul>{items}</ul>"
        result[cid] = (
            f'<nav class="related-reading" aria-label="Further reading">{links}'
            f"<p>Browse the collection · {collection_link(group)}</p></nav>"
        )
    return result
