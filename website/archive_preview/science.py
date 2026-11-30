"""Typeset source-bound paragraphs once, using the bundled Atlas math renderer."""

import json
import re
import subprocess
from html import unescape
from pathlib import Path

# search_pages.prose emits text-only elements whose text is already HTML escaped.
# Match only those marked elements, leaving all other HTML and links intact.
_PROSE = re.compile(
    r"<(?P<tag>[a-z][a-z0-9]*)\b(?P<attrs>[^>]*?\sdata-case-prose\b[^>]*?)>"
    r"(?P<text>[^<]*)</(?P=tag)>"
)


def typeset(html, replacements):
    matches = list(_PROSE.finditer(html))
    nodes = [(unescape(m["text"]), "scientific-prose" in m["attrs"]) for m in matches]
    result = subprocess.run(
        ["node", str(Path(__file__).with_name("mathml.cjs"))],
        input=json.dumps({"nodes": nodes, "replacements": replacements}),
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=30,
    )
    paragraphs = json.loads(result.stdout)
    output = []
    end = 0
    for match, content in zip(matches, paragraphs, strict=True):
        output.extend([html[end : match.start("text")], content])
        end = match.end("text")
    return "".join(output) + html[end:]
