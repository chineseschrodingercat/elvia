"""Shared picture markup for the homepage, reading guides and paper pages.

Every picture is drawn by ``scripts/draw_illustrations.py``. Positions are SVG
attributes because the public content policy does not allow inline styles.
"""

from __future__ import annotations

import json
import re
from functools import cache
from html import escape
from pathlib import Path

PAPER_MAP = Path(__file__).with_name("paper-map.json")
FOLDER = "/assets/illustrations/"
# Left, top, width and height of the part of the frame that a thumbnail shows.
THUMBNAIL = [240, 110, 1440, 900]

SYMBOLS = {
    "alpha": "α",
    "beta": "β",
    "delta": "δ",
    "ell": "ℓ",
    "epsilon": "ε",
    "varepsilon": "ε",
    "Gamma": "Γ",
    "infty": "∞",
    "lambda": "λ",
    "pi": "π",
}


def _label(x, y, text, css="", anchor=""):
    css = f' class="{css}"' if css else ""
    anchor = f' text-anchor="{anchor}"' if anchor else ""
    return f'<text{css} x="{x}" y="{y}"{anchor}>{escape(text)}</text>'


def _figure(name, description, labels):
    return (
        f'<svg class="figure" viewBox="0 0 1120 800" role="img" '
        f'aria-label="{escape(description)}">'
        f'<image href="{FOLDER}{name}.webp" width="1120" height="800"/>{labels}</svg>'
    )


# Each figure draws one finding of one record revision. It explains retained
# preliminary analysis and is never evidence on its own.
FIGURES = {
    "math2025-0071": (
        1,
        _figure(
            "lines",
            "Two parallel edges cut from paper, equally far from the origin "
            "between them.",
            _label(67, 322, "y = 1/4", "math")
            + _label(67, 514, "y = −1/4", "math")
            + _label(616, 466, "origin", "math"),
        ),
        "Problem 1. Equal unsigned offsets can hide distinct lines.",
    ),
    "neurips2025-0016-accelerating-feature-conformal-prediction-via-taylor-approximat": (  # noqa: E501
        1,
        _figure(
            "coverage",
            "Ten white discs sit in a slot. The eleventh, in yellow, lies far "
            "outside it.",
            _label(952, 206, "one coordinate", "on-light", "end")
            + _label(952, 260, "is always missed", "on-light", "end")
            + _label(67, 722, "ten coordinates are always covered"),
        ),
        "Problem 1. An average over coordinates can hide one that is always missed.",
    ),
    "neurips2025-0228-70-size-100-accuracy-lossless-llm-compression-for-efficient-gpu": (  # noqa: E501
        1,
        _figure(
            "decoder",
            "A row of paper tiles ends at the edge of its tray. A yellow frame "
            "covers the last tile and an empty place beyond the tray.",
            _label(67, 350, "stored bytes", "on-light")
            + _label(972, 640, "one place past the end", "on-light", "end"),
        ),
        "Problem 1. The last read also covers one place outside the logical array.",
    ),
    "neurips2025-0169-4d-vla-spatiotemporal-vision-language-action-pretraining-with-c": (  # noqa: E501
        1,
        _figure(
            "patch",
            "A 14 by 14 grid of paper tiles with the four central tiles raised "
            "in yellow.",
            '<rect x="640" y="360" width="372" height="78"/>'
            + _label(664, 415, "4 of 196 are read"),
        ),
        "Problem 1. The inspected resizing rule reads four central pixels.",
    ),
    "neurips2025-0174-policy-optimized-text-to-image-pipeline-design": (
        1,
        _figure(
            "interpolation",
            "Paper bars show two token distributions in two blues and their "
            "normalized geometric mixture in yellow between them.",
            _label(268, 160, "SFT", "on-light", "middle")
            + _label(690, 116, "GRPO", "on-light", "middle")
            + _label(478, 356, "mixture", "on-light", "middle"),
        ),
        "The guidance step yields a normalized mixture of two distributions. "
        "The bar values are invented.",
    ),
}


@cache
def load_places():
    return json.loads(PAPER_MAP.read_text("utf-8"))


def figure(case_id, revision):
    """Return the captioned figure bound to this exact record revision."""
    bound, picture, caption = FIGURES.get(case_id, (None, "", ""))
    if bound != revision:
        return ""
    return (
        f'<figure class="case-figure">{picture}<figcaption>{escape(caption)} '
        "Illustration of the preliminary analysis.</figcaption></figure>"
    )


def locator(place):
    """Mark one paper on the map. A paper without a position gets the plain map."""
    width, height = load_places()["frame"]
    pin = ""
    if place:
        x, y = place
        # Near either end of the map the label slides inwards, over its pointer.
        shift = round(min(max(x, 330), width - 330) - x, 1)
        pin = (
            f'<g class="locator-pin" transform="translate({x} {y})"><g>'
            '<circle r="17"/><path d="M-13-36h26l-13 14z"/>'
            f'<rect x="{shift - 88}" y="-94" width="176" height="59"/>'
            f'<text x="{shift}" y="-54" text-anchor="middle">This paper</text></g></g>'
        )
    label = "This paper on the map of the collection" if place else ""
    role = f'role="img" aria-label="{label}"' if place else 'aria-hidden="true"'
    return (
        f'<svg class="locator" viewBox="0 0 {width} {height}" {role}>'
        f'<image href="{FOLDER}paper-map-1920.webp" width="{width}" '
        f'height="{height}"/>{pin}</svg>'
    )


def plain_title(title):
    """Show the few titles with TeX as readable plain text."""
    text = re.sub(
        r"\\(?:textup|mathrm|text|operatorname|mathbf|mathit)\s*\{([^}]*)\}",
        r"\1",
        title,
    )
    text = re.sub(r"\\math(?:bb|cal|frak|scr)\s*\{?\s*([A-Za-z])\s*\}?", r"\1", text)
    text = re.sub(r"\\([A-Za-z]+)", lambda m: SYMBOLS.get(m[1], ""), text)
    if text.count("$") > 1:
        text = text.replace("$", "")
    text = re.sub(r"[{}\\]", "", text)
    text = re.sub(r"\s*\^\s*", "^", text)
    return " ".join(text.split())
