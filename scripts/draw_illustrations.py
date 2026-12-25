"""Draw the website's paper-cut illustrations and lay out the map of papers.

    uv run --no-project --python 3.12 --with numpy --with opencv-python-headless \
        --with scikit-learn python scripts/draw_illustrations.py

Without options this redraws every picture from the saved positions in
``website/paper-map.json``. Add ``--layout`` after the collection changes to
place the papers again. Positions come from t-SNE on subject words in the public
analysis text, so a new layout moves every paper; check the region names on the
homepage afterwards. These packages are not dependencies of the website.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
POSITIONS = ROOT / "website/paper-map.json"
PICTURES = ROOT / "website/preview/site/assets/illustrations"
COLLECTIONS = ("neurips2025", "icml2025", "math2025")
FRAME = (1920, 1030)
SEA, DEEP, BLUE = "#1a349f", "#14267a", "#2548cc"
LAND = (
    "#2242c2 #2f55da #4a6fe8 #6c8cf0 #90a9f5 #b2c4f9 #d0dcfc #e8eefe #ffffff"
).split()
GOLD, WHITE = "#ffd23f", "#ffffff"


def rgb(value):
    return np.array([int(value[i : i + 2], 16) for i in (1, 3, 5)], np.float32)


def cover(distance):
    """Turn a signed distance in pixels into antialiased coverage."""
    return np.clip(0.5 - distance, 0, 1).astype(np.float32)


class Scene:
    """Flat sheets of paper stacked under one light from the upper left."""

    def __init__(self, width, height, ground):
        self.width, self.height = width, height
        self.image = np.empty((height, width, 3), np.float32)
        self.image[:] = rgb(ground)
        self.y, self.x = np.mgrid[0:height, 0:width].astype(np.float32)

    def blur(self, mask, sigma):
        if sigma < 6:
            return cv2.GaussianBlur(mask, (0, 0), sigma)
        size = (self.width // 4, self.height // 4)
        small = cv2.resize(mask, size, interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), sigma / 4)
        return cv2.resize(small, (self.width, self.height))

    def shift(self, mask, dx, dy):
        matrix = np.float32([[1, 0, dx], [0, 1, dy]])
        size = (self.width, self.height)
        return cv2.warpAffine(mask, matrix, size, borderMode=cv2.BORDER_REPLICATE)

    def sheet(self, mask, color, lift=10, dark=0.42):
        """Add a sheet. ``lift`` in pixels sets how far its shadow falls."""
        far = self.blur(self.shift(mask, lift * 0.75, lift), lift * 0.55 + 1)
        near = self.blur(self.shift(mask, lift * 0.25, lift * 0.3), 2.2)
        shadow = np.maximum(0.75 * far, 0.6 * near) * dark * (1 - mask)
        self.ink(shadow, "#0a1650")
        light = np.clip(mask - self.shift(mask, 1.6, 1.8), 0, 1)[..., None]
        shade = np.clip(mask - self.shift(mask, -1.6, -1.8), 0, 1)[..., None]
        body = rgb(color) + (255 - rgb(color)) * light * 0.4
        body = body * (1 - shade * 0.0875)
        mask = mask[..., None]
        self.image = self.image * (1 - mask) + body * mask

    def ink(self, mask, color, alpha=1.0):
        mask = (mask * alpha)[..., None]
        self.image = self.image * (1 - mask) + rgb(color) * mask

    def box(self, cx, cy, half_width, half_height, radius=0, degrees=0):
        angle = np.deg2rad(degrees)
        u, v = self.x - cx, self.y - cy
        across = np.abs(u * np.cos(angle) + v * np.sin(angle)) - half_width + radius
        down = np.abs(v * np.cos(angle) - u * np.sin(angle)) - half_height + radius
        outside = np.hypot(np.maximum(across, 0), np.maximum(down, 0))
        return cover(outside + np.minimum(np.maximum(across, down), 0) - radius)

    def disc(self, cx, cy, radius):
        return cover(np.hypot(self.x - cx, self.y - cy) - radius)

    def ring(self, cx, cy, radius, half_width=1.6):
        return cover(np.abs(np.hypot(self.x - cx, self.y - cy) - radius) - half_width)

    def grooves(self, cx, cy, half_width, half_height, radius):
        """Cut a slot into the top sheet and return its opening."""
        slot = self.box(cx, cy, half_width, half_height, radius)
        self.ink(slot, SEA)
        self.ink(self.blur(self.shift(1 - slot, 12, 16), 9) * slot, "#0a1650", 0.6)
        return slot

    def save(self, name, quality=88, grain=1.5, size=None):
        rng = np.random.default_rng(3)
        noise = rng.normal(0, 1, (self.height, self.width)).astype(np.float32)
        fine = cv2.GaussianBlur(noise, (0, 0), 1.1)
        coarse = cv2.resize(noise[::4, ::4].copy(), (self.width, self.height))
        coarse = cv2.GaussianBlur(coarse, (0, 0), 5)
        fibre = fine / fine.std() * 0.9 + coarse / coarse.std() * 0.7
        image = np.clip(self.image + fibre[..., None] * grain, 0, 255).astype(np.uint8)
        if size:
            image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        options = [cv2.IMWRITE_WEBP_QUALITY, quality]
        cv2.imwrite(str(PICTURES / name), image[..., ::-1], options)


def words(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(map(words, value))
    if isinstance(value, dict):
        skip = {"revision", "record_digest", "status"}
        return " ".join(words(v) for k, v in value.items() if k not in skip)
    return ""


def current_records():
    for name in COLLECTIONS:
        folder = ROOT / "studies" / name
        notes = json.loads((folder / "case-notes.json").read_text("utf-8"))["cases"]
        latest = {}
        for path in sorted((folder / "records").glob("*.json")):
            record = json.loads(path.read_text("utf-8"))
            kept = latest.get(record["case_id"])
            if kept is None or kept["revision"] < record["revision"]:
                latest[record["case_id"]] = record
        for case_id, record in latest.items():
            yield case_id, record["source"]["title"], words(notes.get(case_id, {}))


def lay_out():
    """Place papers with similar subject words close together."""
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import (
        ENGLISH_STOP_WORDS,
        CountVectorizer,
        TfidfVectorizer,
    )
    from sklearn.manifold import TSNE
    from sklearn.preprocessing import normalize

    ids, titles, texts = zip(*current_records(), strict=True)
    texts = [
        re.sub(r"\\[a-zA-Z]+|\$|[0-9_^{}\\]+", " ", (title + " ") * 4 + text)
        for title, text in zip(titles, texts, strict=True)
    ]
    # Report wording says how a case was written, not what it is about.
    stop = [*ENGLISH_STOP_WORDS] + (
        "major minor paper proof theorem lemma claim result statement stated "
        "equation retained report source page section problem printed evidence "
        "appendix proposition argument example does step following inspected review "
        "check checked position approach towards beyond new using general case note "
        "notes framework based way need know toward large small high low self multi "
        "non problems results theory methods method models model learning efficient "
        "via analysis study revisited improved fast better good applications "
        "application time"
    ).split()
    shape = {
        "ngram_range": (1, 2),
        "stop_words": stop,
        "token_pattern": r"[a-zA-Z][a-zA-Z-]{2,}",
    }
    subject = CountVectorizer(min_df=3, **shape).fit(titles)
    counts = TfidfVectorizer(
        vocabulary=subject.vocabulary_, sublinear_tf=True, **shape
    ).fit_transform(texts)
    common = np.asarray((counts > 0).mean(0)).ravel() >= 0.3
    counts = counts.multiply(~common).tocsr()
    topics = normalize(TruncatedSVD(60, random_state=0).fit_transform(counts))
    points = TSNE(
        2,
        perplexity=28,
        metric="cosine",
        init="pca",
        random_state=4,
        early_exaggeration=16,
    ).fit_transform(topics)
    # The axes carry no meaning. Turn and scale the cloud to fit the frame.
    points = (points - points.min(0)) / np.ptp(points, axis=0) * [1360, 740]
    angle = np.deg2rad(-11)
    turn = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    points = points @ turn.T
    points = (points - points.min(0)) / np.ptp(points, axis=0)
    points = points * [1340, 735] + [290, 212]
    positions = {
        case_id: [round(float(x), 1), round(float(y), 1)]
        for case_id, (x, y) in sorted(zip(ids, points, strict=True))
    }
    payload = {"format_version": "1", "frame": FRAME, "positions": positions}
    POSITIONS.write_text(json.dumps(payload, indent=1) + "\n", "utf-8")


def paper_map():
    """Raise the land where papers are dense and punch one hole per paper."""
    saved = json.loads(POSITIONS.read_text("utf-8"))["positions"]
    points = np.array(list(saved.values()), np.float64) * 2
    width, height = FRAME[0] * 2, FRAME[1] * 2
    counts = np.zeros((height // 2, width // 2), np.float32)
    for x, y in points / 2:
        counts[round(y), round(x)] += 1

    def density(sigma):
        return cv2.GaussianBlur(counts, (0, 0), sigma) * 2 * np.pi * sigma**2

    field = 0.55 * density(17) + density(30) / 2.2 + 0.5 * density(56) / 6
    field = cv2.resize(field, (width, height), interpolation=cv2.INTER_CUBIC)
    field = np.sqrt(np.maximum(cv2.GaussianBlur(field, (0, 0), 3), 0))
    edge = np.clip((height - 20 - np.arange(height, dtype=np.float32)) / 200, 0, 1)
    field *= edge[:, None]
    down, across = np.gradient(field)
    slope = np.sqrt(across**2 + down**2) + 1e-4
    low = 0.62
    high = np.quantile(field[field > low], 0.986)
    scene = Scene(width, height, SEA)
    steps = np.linspace(0, 1, len(LAND)) ** 0.9
    for level, color in zip(low + (high - low) * steps, LAND, strict=True):
        mask = np.clip((field - level) / slope + 0.5, 0, 1).astype(np.float32)
        scene.sheet(mask, color, lift=14, dark=0.56)
    grid_y, grid_x = np.mgrid[0:24, 0:24].astype(np.float32)
    rims = np.zeros((height, width), np.float32)
    holes = rims.copy()
    for x, y in points:
        left, top = int(x) - 11, int(y) - 11
        for layer, offset, radius in ((rims, 1.5, 5.0), (holes, 0, 4.7)):
            distance = np.hypot(
                grid_x + left - x - offset * 0.8, grid_y + top - y - offset
            )
            patch = layer[top : top + 24, left : left + 24]
            np.maximum(patch, cover(distance - radius), out=patch)
    scene.ink(rims, WHITE, 0.6)
    scene.ink(holes, DEEP, 0.95)
    scene.save("paper-map.webp", 84)
    scene.save("paper-map-1920.webp", 84, size=FRAME)


def lines():
    """y = 1/4 and y = -1/4: two edges equally far from the origin."""
    scene = Scene(1120, 800, "#2242c2")
    middle, gap = 400, 150
    for color, step in (("#4a6fe8", 0), ("#90a9f5", 62), ("#d0dcfc", 122)):
        above = cover(scene.y - (middle - gap - step))
        below = cover((middle + gap + step) - scene.y)
        scene.sheet(np.maximum(above, below), color, lift=17, dark=0.58)
    scene.ink(cover(np.abs(scene.y - middle) - 1.5), "#90a9f5", 0.7)
    for side in (-1, 1):
        scene.sheet(scene.box(560, middle + side * gap / 2, 7, gap / 2), GOLD, 7, 0.5)
    for side in (-1, 1):
        scene.sheet(scene.box(560, middle + side * gap, 44, 7), GOLD, 6, 0.5)
    scene.sheet(scene.disc(560, middle, 25), WHITE, 9)
    scene.save("lines.webp")


def coverage():
    """Eleven coordinates: ten sit in the interval, one never does."""
    scene = Scene(1120, 800, "#d0dcfc")
    steps = ("#c2d0fb", "#a9bdf8", "#8ea7f4", "#6c8cf0", "#4a6fe8")
    for i, color in enumerate(steps):
        scene.sheet(cover(104 + i * 78 - scene.y), color, lift=13)
    slot = 592
    scene.grooves(560, slot, 498.4, 47, 47)
    centres = np.linspace(560 - 451.4, 560 + 451.4, 11)
    for x in centres[:10]:
        scene.sheet(scene.disc(x, slot, 30), WHITE, 6, 0.55)
    scene.ink(scene.ring(centres[10], slot, 29), "#90a9f5")
    scene.sheet(scene.disc(centres[10], 216, 34), GOLD, 22, 0.5)
    scene.save("coverage.webp")


def decoder():
    """The last window reads one stored byte and one place past the array."""
    scene = Scene(1120, 800, "#2f55da")
    scene.sheet(cover(330 - scene.y), "#4a6fe8", 15)
    scene.sheet(cover(196 - scene.y), "#90a9f5", 15)
    row, tile = 470, 104
    scene.sheet(scene.box(410, row, 440, 78), SEA, 14)
    centres = [410 - 3.5 * tile + i * tile for i in range(8)]
    for i, x in enumerate(centres):
        color = "#d0dcfc" if i % 2 else "#b2c4f9"
        scene.sheet(scene.box(x, row, 45, 52, 3), color, 7, 0.5)
    outside = centres[-1] + tile + 28
    empty = scene.box(outside, row, 45, 52, 3)
    inner = scene.box(outside, row, 42, 49, 2)
    scene.ink(empty - inner, "#d0dcfc")
    middle, half = (centres[-1] + outside) / 2, (outside - centres[-1]) / 2 + 66
    frame = scene.box(middle, row, half, 74, 4) - scene.box(
        middle, row, half - 13, 61, 2
    )
    scene.sheet(frame, GOLD, 16, 0.55)
    scene.save("decoder.webp")


def patch():
    """A 14 x 14 patch: the inspected rule reads the four central pixels."""
    scene = Scene(1120, 800, "#2f55da")
    count, pitch, rng = 14, 50, np.random.default_rng(5)
    left, top = 560 - count * pitch / 2, 400 - count * pitch / 2
    scene.sheet(scene.box(560, 400, 372, 372, 4), SEA, 16)
    tones = ("#90a9f5", "#b2c4f9", "#d0dcfc", "#a0b5f7")
    masks = [np.zeros((800, 1120), np.float32) for _ in tones]
    chosen = np.zeros((800, 1120), np.float32)
    for i in range(count):
        for j in range(count):
            x, y = left + (j + 0.5) * pitch, top + (i + 0.5) * pitch
            if i in (6, 7) and j in (6, 7):
                np.maximum(chosen, scene.box(x, y, 24, 24, 2), out=chosen)
            else:
                mask = masks[rng.integers(4)]
                np.maximum(mask, scene.box(x, y, 21.5, 21.5, 2), out=mask)
    for mask, color in zip(masks, tones, strict=True):
        scene.sheet(mask, color, 5, 0.5)
    scene.sheet(chosen, GOLD, 20, 0.62)
    scene.save("patch.webp")


def interpolation():
    """Two choices of token and their geometric mixture. Values are invented."""
    scene = Scene(1120, 800, "#d0dcfc")
    scene.sheet(cover(150 - scene.y), "#e8eefe", 12, 0.3)
    base = np.array([1.5, 2.5, 1.9, 0.9, 0.4, 0.1])
    tuned = np.array([0.1, 0.7, 1.7, 2.6, 1.6, 0.5])
    mixed = (base + tuned) / 2
    rows = [np.exp(v) / np.exp(v).sum() for v in (base, mixed, tuned)]
    floor, scale = 690, 1180
    for i in range(6):
        centre = 150 + i * 164
        for k, (row, color) in enumerate(
            zip(rows, ("#90a9f5", GOLD, "#2f55da"), strict=True)
        ):
            tall = row[i] * scale
            x = centre + (k - 1) * 46
            bar = scene.box(x, floor - tall / 2 + 30, 21, tall / 2 + 30)
            scene.sheet(bar, color, 14 if k == 1 else 8, 0.5)
    scene.sheet(cover(floor - scene.y), "#4a6fe8", 12, 0.4)
    scene.save("interpolation.webp")


def report():
    """A report with one line lifted out and checked."""
    scene = Scene(1360, 960, BLUE)
    for dx, dy, turn, color in (
        (-64, 34, -9, "#4a6fe8"),
        (-26, 14, -5, "#90a9f5"),
        (18, -4, -1, WHITE),
    ):
        cx, cy = 680 + dx, 480 + dy - 8
        scene.sheet(scene.box(cx, cy, 285, 396, 3, turn), color, 20, 0.5)
    angle = np.deg2rad(-1)

    def place(u, v):
        return (
            cx + u * np.cos(angle) - v * np.sin(angle),
            cy + u * np.sin(angle) + v * np.cos(angle),
        )

    def bar(start, end, v, height):
        x, y = place((start + end) / 2, v)
        return scene.box(x, y, (end - start) / 2, height / 2, 1, -1)

    scene.ink(bar(-225, 60, -318, 20), DEEP)
    scene.ink(bar(-225, -40, -282, 12), "#90a9f5")
    body = (-222, 225), (-190, 225), (-158, 140), (-92, 225), (-60, 190), (74, 225)
    body += (106, 225), (138, 225), (170, 60), (236, 225), (268, 225), (300, 150)
    for v, end in body:
        scene.ink(bar(-225, end, v, 11), "#b2c4f9")
    scene.sheet(bar(-262, 330, 8, 62), GOLD, 18, 0.5)
    scene.ink(bar(-225, 150, 8, 13), DEEP)
    tick = [np.array(place(272 + u, 8 + v)) for u, v in ((-19, 1), (-5, 15), (21, -15))]
    for start, end in zip(tick, tick[1:], strict=False):
        step = end - start
        u, v = scene.x - start[0], scene.y - start[1]
        along = np.clip((u * step[0] + v * step[1]) / (step @ step), 0, 1)
        distance = np.hypot(u - along * step[0], v - along * step[1])
        scene.ink(cover(distance - 5), DEEP)
    # A plain ground blends with the page behind it.
    scene.save("report.webp", 92, grain=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", action="store_true", help="Place the papers again")
    if parser.parse_args().layout:
        lay_out()
    PICTURES.mkdir(parents=True, exist_ok=True)
    for draw in (
        paper_map,
        lines,
        coverage,
        decoder,
        patch,
        interpolation,
        report,
    ):
        draw()
        print("Drew", draw.__name__)
