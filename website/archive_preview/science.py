"""Typeset source-bound paragraphs once, using the bundled Atlas math renderer."""

import json
import re
import subprocess
from html import escape, unescape
from pathlib import Path

# search_pages.prose emits text-only elements whose text is already HTML escaped.
# Match only those marked elements, leaving all other HTML and links intact.
_PROSE = re.compile(
    r"<(?P<tag>[a-z][a-z0-9]*)\b(?P<attrs>[^>]*?\sdata-case-prose\b[^>]*?)>"
    r"(?P<text>[^<]*)</(?P=tag)>"
)


def _render_nodes(nodes, replacements, output="mathml"):
    result = subprocess.run(
        ["node", str(Path(__file__).with_name("mathml.cjs"))],
        input=json.dumps(
            {"nodes": nodes, "replacements": replacements, "output": output}
        ),
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=30,
    )
    return json.loads(result.stdout)


def title_html(title, replacements):
    # The index uses revision-bound replacements for dollar-delimited titles.
    # An unmatched dollar in a price is ordinary text.
    matched = [item for item in replacements if item["source"] == title]
    if not matched and not any(
        marker in title for marker in (r"\(", r"\[", r"\)", r"\]")
    ):
        return escape(title)
    # KaTeX's visual layer supplies the same math alphabets as the index;
    # the MathML layer retains the accessible notation.
    return _render_nodes([(title, False)], matched, "htmlAndMathml")[0]


def typeset(html, replacements):
    matches = list(_PROSE.finditer(html))
    nodes = [(unescape(m["text"]), "scientific-prose" in m["attrs"]) for m in matches]
    paragraphs = _render_nodes(nodes, replacements)
    output = []
    end = 0
    for match, content in zip(matches, paragraphs, strict=True):
        output.extend([html[end : match.start("text")], content])
        end = match.end("text")
    return "".join(output) + html[end:]
