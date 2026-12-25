# Illustrated presentation and a map of the collection

Date: 25 December 2026. Status: accepted by the maintainer.

The site had no pictures. The maintainer asked for a more inviting interface
and approved a paper-cut design with one condition: the Major assessment keeps
its red mark. The list and the paper pages now use the same colour for each
assessment.

## What changes

- The homepage opens with a relief map of the 1,214 published papers. Hovering
  names a paper and a click opens it. The Atlas list offers the same papers to
  keyboard and touch readers.
- Atlas rows show a thumbnail of the map with the paper marked. Each paper page
  opens with the full map and a "This paper" pin.
- The five worked cases carry one figure each, on the homepage, the reading
  paths page and the paper page.
- All public pages share one header, footer, type scale and blue palette.

Records, assessments, review status, search, accounts, permissions and the
contribution workflow do not change. The maintainer preview keeps its layout.

## What the map means

Positions come from t-SNE on TF-IDF vectors of the public analysis text, limited
to words that also occur in paper titles. Land rises where many papers meet.
Region names were read from the titles in each area and are approximate. Axes,
distances and heights have no scientific meaning and say nothing about quality.
The homepage states this next to the map.

`website/paper-map.json` stores the positions, so a rebuild never moves a paper.
A paper without a position is still published and shows the map without a pin; a
test then asks for a new layout before release.

## What the figures mean

`website/illustrations.py` binds each figure to one case and one revision. A new
revision hides the figure until someone checks it against the new text. Captions
say that a figure illustrates preliminary analysis. A figure is not evidence.

## Drawing and delivery

`scripts/draw_illustrations.py` draws every picture from code. There are no stock
or generated photographs. Its imaging packages are not website dependencies.
Pictures are WebP files under `/assets/illustrations/` with a one-day cache, as
are the fonts. SVG attributes carry positions because the content policy does not
allow inline styles. Pages stay complete when a picture or the map fails to load.

After the collection changes, run the script with `--layout`, check the region
names and the three pins on the homepage, and rerun the tests.
