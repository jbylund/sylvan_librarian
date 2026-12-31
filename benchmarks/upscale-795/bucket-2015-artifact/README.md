# Bucket: 2015 / black / no-fx / artifact / no-box / stamped

First bucket built end to end, used to pin down the 2015-frame bounds before scaling to the other 81.

Bucket key: `frame=2015`, `border_color=black`, `frame_effects=()`, frame colour `artifact`
(colourless with Artifact in the type line), no P/T or loyalty box, rare/mythic (so it carries the
holo stamp). 970 high-res donors available; **40 fetched**, which the depth curve shows is past the
point of useful returns.

Black Lotus 30A #228 is in this bucket.

## Donors came from our own CDN, not Scryfall

[../renderer/fetch_bucket.py](../renderer/fetch_bucket.py) pulls `img/{set}/{collector_number}/1/745.webp` from
`d1hot9ps2xugbc.cloudfront.net`. 1 of 41 candidates was absent from the bucket, so sync coverage is
near-complete for this group. Capped at 2 donors per set so no single set's frame quirks dominate.

We store only webp — [copy_images_to_s3.py](../../../scripts/copy_images_to_s3.py) uploads four
widths (280/388/538/745) at q75 and discards the PNG. `ORIGINAL_KEY = "o"` is defined but never added
to the `sizes` dict, so `o.webp` 403s. That costs nothing here: `XLARGE_WIDTH == ORIGINAL_WIDTH == 745`,
so the widest webp is full resolution, and measured against the Scryfall PNG for the same card it has
bevel edge contrast 162.4 vs 157.1 and flat-region noise 48.66 vs 49.18 — the 8.04 mean difference
lands in the noise band, which the merge suppresses.

## Bounds

Measured on the blank after aligning it to 30A, so the numbers are valid in target coordinates.
Cross-checked against 30A's own edges at twelve independent locations: **worst disagreement 1.66 px**,
most under half a pixel.

| element | y0 | y1 | x0 | x1 |
|---|---|---|---|---|
| border inner | 30 | 1011 | 30 | 715 |
| title bar | 52 | 104 | 52 | 698 |
| art window | 118 | 581 | 55 | 689 |
| type bar | 588 | 639 | 52 | 697 |
| text box | 646 | 966 | 49 | 689 |
| holo stamp | 950 | 976 | 330 | 414 |
| bottom lines | 972 | 1014 | 30 | 715 |

Art window is 634 × 463, aspect 1.3693 — independently consistent with the 1.372 read off the 30A
frame directly.

Working interiors, inset from the rounded caps. **An inpaint ramp must never cross a cap curve** — that
is what squared off the title bar in an earlier build.

| region | y0 | y1 | x0 | x1 |
|---|---|---|---|---|
| title interior | 58 | 102 | 68 | 680 |
| type interior | 594 | 634 | 62 | 640 |
| text interior | 652 | 958 | 56 | 682 |
| mana cost slot | 58 | 102 | 600 | 694 |
| set symbol slot | 592 | 636 | 600 | 693 |

See [bounds-overlay.png](./bounds-overlay.png) for the boxes drawn on the blank, and
[bounds-2015.json](./bounds-2015.json) for the machine-readable version.

## What survives the merge, in this bucket

| survives | needs inpaint then re-render |
|---|---|
| frame, bevels, borders, rounded caps | title (name + mana cost) — strong ghost |
| holo stamp | type line — see below |
| copyright line (year aside) | set symbol slot — merges to mush |

**The type line is the new problem.** Dropping exact `type_line` from the bucket key means every donor
starts with "Artifact", so that word merges through crisply — but a ghost of "— Equipment" sits behind
it, being the most common subtype. So the type bar needs an inpaint *and* a re-render from `type_line`.
For Black Lotus specifically the type line is exactly "Artifact" and could be left standing, but that
does not generalise.

There is also a faint date ghost in the art window's bottom-right from merged artist signatures.
Harmless — the art window is replaced wholesale.

## Files

| file | what |
|---|---|
| `blank-raw-median-40.png` | median of the 40 CDN donors, no cleanup |
| `blank-title-inpainted.png` | after the title-bar ghost inpaint |
| `blank-aligned-to-30a.png` | aligned to the target; the one the bounds were measured on |
| `bounds-overlay.png` | bounds drawn on the aligned blank |
| `bounds-2015.json` | bounds and derived working regions |
| `donor-manifest.json` | the 40 donors used, with set / collector number |
| `edge-scan-raw.json` | raw gradient-peak scan output |

## Measurement gotchas specific to deriving bounds

- **Measure on the blank, not the target.** The template is sharp and text-free, so edges can be
  scanned anywhere. Then align template to target and the same bounds apply.
- **Average a central column band for horizontal edges** (x 260–500). Averaging full width smears the
  rounded caps into the profile.
- **Measure each bar's vertical extents from rows just inside it, above any text** — title bar from
  rows 55–65, type bar from 591–601. Scanning through the glyph band returns the text's own edges.
- **Right-hand bar edges are weaker than the left** (grad ~13 vs ~27) and need a lower threshold.
- **Don't measure through your own inpaint boundary.** An early scan reported a strong `x=68` edge in
  the title bar that was purely the edge of the region I had inpainted.

## Not done yet

Only the bounds are pinned. Rebuilding Black Lotus on this 40-donor CDN blank, re-rendering the type
line, and comparing against the current 82-donor build is the next step. The 1997-frame half of 30A
needs its own bounds derived the same way — none of these numbers transfer.
