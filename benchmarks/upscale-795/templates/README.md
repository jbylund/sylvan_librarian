# Blank frame templates, 2015 frame

Six buckets built end to end at the agreed depth of 40 donors, all fetched from our own CDN. Start
with [contact-sheet.png](./contact-sheet.png).

| bucket | donors available | title ghost | type ghost |
|---|---|---|---|
| `artifact / none / stamped` | 970 | 21.4 → 0.00 | 19.2 → 0.03 |
| `W / none / unstamped` | 1,455 | 25.1 → 0.00 | 17.3 → 0.18 |
| `U / pt / unstamped` | 1,632 | 22.2 → 0.00 | 22.7 → 0.11 |
| `R / pt / stamped` | 1,164 | 21.7 → 0.00 | 21.0 → 0.08 |
| `land / none / unstamped` | 3,464 | 12.3 → 0.00 | 12.4 → 0.00 |
| `multicolor / none / unstamped` | 632 | 24.1 → 0.00 | 20.9 → 0.19 |

All are `frame=2015`, `border_color=black`, `frame_effects=()`, not full-art. CDN coverage is
essentially complete: 2 misses across 240 fetches.

## Method

[../renderer/fetch_bucket.py](../renderer/fetch_bucket.py) pulls `img/{set}/{cn}/1/745.webp`, capped at 2 donors per set.
[../renderer/build_templates.py](../renderer/build_templates.py) registers them to each other on the left border strip,
median-merges, then rebuilds the title and type bars text-free.

Bar rebuild: trace the bar's rounded outline per row, then fill `L+1 … R-1` with the row's own
background level, taken as the **per-row 88th percentile of the bar interior**. Filling to the traced
outline rather than a bounding box is what keeps the rounded caps intact. One pass removes the name and
mana cost (title bar) and the type line and set symbol (type bar).

`PLATEAU_Q = 88` is validated against hand-picked ghost-free column bands on 10 bar/bucket pairs:
q85–q90 agree with them to 0.3–1.4 levels, q75 runs low (text drags it down), q99 high (catches
highlights).

### The boundary trace must not be able to see a glyph

The first version searched `xa ± 14` for the boundary gradient. Type lines start about 10 px inside the
bar edge, so on the red creature bucket the trace locked onto the **first letter of "Creature"** for 15
consecutive rows:

```
53 53 52 51 51 50 50 49 49 48 48 48 47 47 47 47 46 65 65 65 64 64 64 63 63 64 64 64 64 65 65 65 46 46 ...
```

The fill then began at x=66 for those rows, leaving the bar interior from 47–65 untouched — a visible
glyph fragment beside the cap plus a step in the outline. Fixes, all in `trace()`:

- the window is now **asymmetric**, `TRACE_OUT = 11` outside the edge and `TRACE_IN = 6` inside, so it
  cannot reach the glyphs;
- a 5-row median filter smooths the outline;
- values are clamped to `median ± CLAMP` (7 px) — without this, two rows traced to x=41, outside the
  bar, and the fill erased the frame rule, leaving a light notch at the bottom-left corner;
- `ROW_INSET = 2` trims the top and bottom rows so the bar's own rules are never filled, and the fill
  is inset 2 px from the traced boundary.

### The fill must start at the plateau, not at the boundary

Fixing the trace exposed a second bug: the fill was starting 2 px inside the traced boundary, but the
bar's bright interior does not begin there. Between the outer dark rule and the plateau sits an inner
bevel shadow about 7 px wide. Filling over it replaced a gradual ramp with a one-pixel cliff:

```
y=633  raw    ... 91  31  19 | 72 106 106 106 125 164 199 207 ...
       broken ... 91  31  19 | 211 211 211 211 211 211 211 211 ...
       fixed  ... 91  31  19 | 72 106 106 106 125 164 199 211 ...
```

So the fill now walks inward from each boundary until the row reaches `plateau - PLATEAU_TOL`, and
starts there. The bevel survives intact; only the plateau is overwritten. Bevel level in the strip just
inside the left boundary, raw → built, across the six buckets: 167→182, 199→210, 169→171, 176→177,
156→158, 120→123. The first two still lift slightly, the rest are within ~2 levels.

See [cap-trace-fix-type.png](./cap-trace-fix-type.png) and
[cap-trace-fix-title.png](./cap-trace-fix-title.png) (raw left, built right, 6×).

An earlier version searched for a ghost-free column band per bucket. It failed on
`R / pt / stamped` — red creature type lines ("Creature — Goblin Warrior") leave no clean window in the
middle of the bar. The fixed percentile has no such failure mode and one fewer per-bucket parameter.

## What actually gets modified

[inpaint-bounds.png](./inpaint-bounds.png) shows it in red. The build touches **8.01% of the card**, in
exactly two row bands:

```
touched row bands: [(53, 102), (589, 637)]     # title bar, type bar
text box (y646-966) pixels touched: 0
```

The **text box is never modified**. Faint specks visible there are median residue — line-start letters
and baselines align across cards — not inpainting. Residue by row, for the artifact bucket:

| region | residual |
|---|---|
| y 652–681 (top edge) | 20.8 |
| y 742–861 (middle) | 6.6–10.3 |
| y 952–957 (bottom edge) | 19.1 |

Part of the edge figure is the box's own inner bevel, which the metric counts as darkness. Per-bucket
untouched text box residue ranges 3.40 (U/pt) to 9.44 (artifact).

### The text box residue is a floor, not a sample-count problem

Rebuilt the artifact bucket's text box at increasing depth (970 donors available):

| n | plain median residual | noise |
|---|---|---|
| 40 | 10.90 | 6.69 |
| 100 | 10.99 | 6.63 |
| 200 | 10.97 | 6.55 |

Flat. A masked median over the text box (drop each donor's ink pixels, median the rest) helps two
buckets and hurts four — 9.44→7.80 and 9.05→7.90 versus e.g. 3.40→3.54 — because dropping ~6 of 40
samples costs more noise than the ink removal buys. At depth it gets *worse*, not better: 9.19 at n=40
but 10.0 at n=100 and n=200. `clean_textbox()` is kept in `../renderer/build_templates.py` but deliberately not
called, with the reason recorded inline.

Two attempts to calibrate how much of the residue is genuine leftover text versus the box's legitimate
parchment texture both failed: the only 2015-frame cards with neither oracle nor flavour text are Secret
Lair sticker sheets (different layout entirely), and filtering for a single short oracle line yielded
only 2 usable cards whose "empty" lower box measured residual 50–67, so the region was not actually
empty. **How much of the ~9 is real text is therefore unresolved.**

## Rejected: masking dark pixels out of the median

The appealing idea is to exclude text pixels per-donor and median only the clean ones, which would keep
the bar's inner bevel instead of flattening it. It does not work at this depth. Per-pixel ink coverage
across 40 donors, in the flat middle of each bar:

| | title bar | type bar |
|---|---|---|
| pixels with any ink | 96.7% | 97.4% |
| coverage at p90 | 45% of donors | 25% |
| coverage at p99 | 60% | **100%** |
| max coverage | 82.5% | **100%** |

Text is not a minority at these pixels — glyph baselines and cap heights align across cards. Clearing a
45%-coverage pixel needs an order statistic above q95, which brightens badly, and in the type bar some
pixels carry ink in *every* donor (the shared word "Artifact"), so no percentile clears them at any
depth. Measured in the flat middle of the type bar, true background ≈ 209:

| estimator | residual ink | mean level |
|---|---|---|
| raw median | 158.6 | 209.2 |
| **per-row q88 fill** | **9.6** | **219.5** |
| per-pixel q80 across donors | 98.5 | 222.3 |
| per-pixel q90 across donors | 93.1 | 237.9 |

Every per-pixel percentile that removes meaningful ink brightens *more* than the per-row fill and still
leaves ~10× the residue. Two other variants also failed: masking relative to the per-pixel consensus is
circular (the ghost is in the median, so donors carrying text agree with it and the clean ones get
flagged), and an absolute darkness threshold cannot be calibrated because the type line starts at x≈62,
at the bar's interior edge, leaving no text-free strip to measure against.

Where it *would* work: the title bar with a much deeper stack. Names vary far more than type lines, so
at ~400 donors a 45%-coverage pixel still has ~220 clean samples. The type bar cannot be rescued that
way, but its type line has to be re-rendered from `type_line` regardless.

## Also rejected: mirroring the left cap

Tried reconstructing the right cap by mirroring the text-free left cap about the bar's centre axis, to
preserve the inner bevel under the mana cost and set symbol. It measured *worse than doing nothing* at
the right end — ghost 36.1 and 44.5 versus 28.7 and 30.1 for the untouched original — because the mirror
axis put the left cap's outer dark rule inside the real right rule. The plain fill gets 5.6 and 3.8
there. Dropped.

## What the plain fill costs

The bar's inner bevel gradient near the caps reads flat: the type bar's right-end profile comes out
219, 219, 219 … 213, 205 where the real interior shades. Not visible at 1×, and not obviously visible
at 7× either.

## Still to do

- Re-render the type line from `type_line` for every card — the shared prefix means it cannot be left
  standing except by accident.
- Derive equivalent bounds for the 1997 frame; none of the 2015 numbers transfer, and 30A needs both.
- Rebuild Black Lotus on one of these templates and compare against the current build.
