# Generic card renderer + hold-out quality test

The goal is to reconstruct **any** card from (1) a blank template for its bucket and (2) its data
fields — name, type line, oracle text, flavour, mana cost, power/toughness. That is what makes this a
placeholder generator rather than a one-off restoration of Black Lotus.

## The hold-out test

[holdout.py](./holdout.py) rebuilds a card that **already has a high-res scan** and scores against it.

- the target is excluded from its own bucket's donor pool, so the template cannot contain it
- the art window is excluded from scoring — artwork is a separate mechanism
- what is measured is exactly what a placeholder needs: frame fidelity and text-layout fidelity

This is the first ground truth in the whole exercise. Every earlier text measurement was fitted
against a *blurred* original, which is what contaminated the oracle placement on Black Lotus.

Current state, median over 4 hold-out cards in the `2015/black/artifact/none/stamped` bucket, PSNR of
the blank template vs the same template with text rendered:

| region | blank | rendered | delta |
|---|---|---|---|
| title bar | 11.47 | **13.24** | **+1.76** |
| type bar | 13.51 | **14.54** | **+1.03** |
| text box | 17.30 | **17.57** | **+0.27** |
| outer frame | 15.98 | **16.40** | **+0.42** |

Every region is above the blank baseline. The text box moved −1.27 → −0.82 → −0.32 → +0.27 as each bug
below came out. See `figures/holdout-full-card.png` for real vs rendered.

## Position text by the baseline, never by the ink box

The single largest text bug: `draw_text` solved its y from `base - bb[3]`, the ink box bottom. That puts
the *lowest ink* on the baseline, so a fragment containing descenders rides higher than one without —
splitting a line into `["Red spells you cast cost ", "{1}", " less to cast."]` gave the two halves
different vertical positions, and the line visibly broke around the symbol
(`figures/baseline-alignment-fix.png`).

It also silently mispositioned any name or type line containing `g j p q y`, which is why fixing it
gained 1.4 dB in the title bar — more than any other single change.

The baseline is `y + ascent` for PIL's default anchor, so solve for y from `font.getmetrics()`.

Horizontally the same distinction applies: ink-left alignment and advance-width stepping cannot be
mixed or the line drifts across tokens. The oracle run uses pen positions throughout, with the pen
origin chosen so the *first* token's ink lands on the calibrated x=66.

**Ink bounding boxes are for measurement, not layout.** This bit twice — here, and with `getbbox`
swallowing the spaces around inline symbols.

## Calibrated constants (2015 frame)

Measured off high-res scans by [calib.py](./archive/calib.py), not fitted to any single card.

| element | value | scatter |
|---|---|---|
| name size | 38.75 | sd 0.48 |
| name left x | 64 | sd 1.39 |
| name baseline | 93 | sd 1.84 |
| type line size | 32.75 | sd 0.49 |
| type line left x | 64 | sd 1.38 |
| type line baseline | 625.5 | sd 2.15 |
| oracle max size | 36.75 | sd 0.26 |
| text box usable | y 652–958, x 66–688 | |

Both text left edges landing on exactly 64 is a real frame constant, not a coincidence of fitting.

Measurement notes that cost time:

- **Restrict to the bar interior.** Scanning y 52–104 for the name finds the bar's own dark rules, not
  the text — 14 of 18 cards reported a bogus width of 543 and baseline 103.
- **Use descender-free strings for baselines.** With descenders the ink-box bottom is not the baseline;
  filtering `[gjpqy,]` dropped baseline scatter from 2.9 px to 1.8 px.
- **Solve size from ink width, not centroid alignment.** Centroid matching gave sd 12.67 on the left
  edge because it only works when glyph shapes match exactly. Ink width gave sd 1.39.

## Shrink-to-fit

MTG reduces oracle text size to fit the box. Two bugs found here, both via the hold-out score:

1. **A height-only fit criterion is wrong.** With 1–2 lines almost any size passes a height check, so
   the fitter returned the maximum (38) — roughly 1.5× too large. Fixed by capping at the measured
   maximum of 36.75.
2. **Line count must be minimised before size is maximised.** At 36.75 a line can overflow the width by
   a few px, wrap to two lines, and still pass the height check. The real card drops a fraction of a
   point and stays on one line. `fit_oracle` now sorts on `(line_count, -size)`.

With both fixed, all four hold-out cards render on one line at 36.50–36.75, matching the real cards.

## Horizontal alignment: unresolved, left-justified by decision

Real cards mix left-justified and centred rules text. One clean single-line reading centred on the card
axis (`Armageddon`, ink centre 373.5 against an axis of 372.5) and `Counterspell` likewise, but several
other measurements were contaminated by the text box bevel and could not confirm a rule. Multi-line
cards do share a left edge (`Exile`, both lines at x=66).

Left-justified always, until the rule is established.

## Mana symbols

[mana.py](./mana.py). The font supplies only the inner glyph, so the disc is drawn: filled circle, drop
shadow 2 px down-right, glyph on top. See `figures/mana-symbols.png`.

Colours and the glyph ratio come from **our own** mana CSS in
[subset_mana_font.py](../../../scripts/subset_mana_font.py), which is more authoritative than measuring
pixels — my pixel averages ran light because they included the disc highlight:

| | |
|---|---|
| generic disc | `#beb9b2` |
| W / U / B / R / G | `#fdfbce` / `#bcdaf7` / `#a7999e` / `#f19b79` / `#9fcba6` |
| colourless `{C}` | `#d0c6bb` |
| glyph | `#111` |
| glyph size | `0.95em` of the disc (from `.ms-cost`) |

448 codepoints are parsed out of the CSS, so hybrids, phyrexian and the rest are addressable.
Placement measured on high-res scans:

| | value | scatter |
|---|---|---|
| title bar disc diameter | 33 | |
| title bar pitch (centre-to-centre) | 39.86 | sd 1.11 |
| right edge of rightmost symbol | 686.4 | sd 2.09 |
| title bar centre y | 78.7 | |
| inline disc / oracle size | 0.70 | see below |

Two bugs worth remembering:

- **`getbbox` is the ink box, not the advance width.** Using it for layout dropped the spaces around
  inline symbols so tokens butted together. `getlength` is correct. The wrapper also has to measure a
  `{...}` token as a disc rather than as its literal characters.
- **The inline diameter measurement was wrong.** It returned 0.585 × text size (sd 2.78, n=8) and
  rendered visibly too small — it was finding the glyph, not the disc. Set to 0.70 from the text's cap
  height (0.68 em for MPlantin). A second attempt to measure it by colour saturation found no samples,
  because inline symbols are not at a fixed row.

## What is still wrong

- **Text box is net −0.32 dB.** Size, line count and symbols now match, so the residual is some mix of
  vertical placement and glyph weight.
- **Set symbol** is the most visible remaining gap — blank in the type bar. Per set × rarity, so a
  cross-set merge cannot supply it.
- **Flavour text**, the divider above it, and **power/toughness** are not implemented.
- **Bottom lines** — collector number, set code, artist, copyright.
- **Colour cast**: the template reads lighter and less blue than the real scan. That is a template-level
  issue, not a renderer one.
- **Set symbol** is not solvable from a cross-set merge; it is per set × rarity.
- Only the 2015 frame is calibrated. The 1997 frame needs its own constants, and 26 of 30A's 52 buckets
  are retro frame.

## Files

| file | what |
|---|---|
| `render_card.py` | the renderer: constants, wrap, shrink-to-fit, draw |
| `holdout.py` | hold-out harness: template excluding the target, region scoring |
| `archive/calib.py` | measurement helpers for calibrating against high-res scans |
| `calib_fixed.json`, `calib_oracle.json` | measured constants |
| `figures/holdout-ruby-medallion.png` | real (top) vs rendered (bottom), text box and type bar |

---

# Wide hold-out set, P/T and flavour text

## The wide set overturned the narrow result

The earlier scores came from 4 cards in one bucket, all Medallions with near-identical text. On 36 cards
spanning 8 frame colours, both box types, both stamp states, and the layout features that matter
(24 multi-paragraph, 25 with flavour text, 16 with inline symbols, 13 with P/T, 10 with 3+ mana symbols):

| region | blank | rendered | delta |
|---|---|---|---|
| title bar | 12.32 | 13.31 | **+0.99** |
| type bar | 14.16 | 15.26 | **+1.10** |
| text box | 13.09 | 11.04 | **−2.06** |
| outer frame | 14.15 | 13.08 | −1.08 |

The +0.27 text box reported on the narrow set was an artifact of those four look-alikes. Title bar and
type bar are genuine gains and hold up across the wide set. The text box is a real regression: rendering
text there is **worse than leaving it blank**.

Selection is in `holdout_set.py`, one card per (bucket × text-shape) cell so the set spans both axes.
Per-card results in `archive/eval_holdout.json`; `figures/holdout-contact-sheet.png` shows six pairs.

## Why the text box is negative

A uniform −2 dB across *every* feature — flavour and no-flavour, multi-para and single, P/T and not, all
oracle lengths (−1.20 to −2.06, no outliers) — rules out any one layout feature. It is a systematic
placement error: misplaced ink adds error where the real card is blank *and* leaves the real text
unmatched, roughly doubling the residual versus rendering nothing.

Alignment is **not** the cause. For the three hold-out cards whose line splitting is trustworthy, the
measured block top matches vertical centring within 2 px:

| card | lines | actual top | centred predicts |
|---|---|---|---|
| Inexorable Blob | 4 | 698 | 697.5 |
| Assemble the Legion | 5 | 698 | 696.5 |
| Fact or Fiction | 4 | 717 | 715.5 |

## Blocked on an unreliable line detector

The oracle block geometry is not pinned down, and the reason is the measurement, not the renderer.
`linerows`-style splitting **merges adjacent lines** — Guttersnipe reads as two "lines" of height 106,
which is three merged — and it has produced two contradictory line pitches from the same corpus:

- **37.12 px** (sd 0.30) over a 12-card sample, apparently constant across 2–5 lines
- **43 px** from Greenwood Sentinel's cleanly separated pair

`ORACLE_MAX` was moved 36.75 → 34.75 and `LEAD_RATIO` 1.16 → 1.07 on the strength of the first figure.
The score moved −2.18 → −2.06, i.e. barely, which is consistent with that figure being wrong.

**Do not tune these constants further until the line detector is trustworthy.** What it needs: a
threshold that cannot latch onto the text box bevel (the recurring failure all day — an absolute cut
works where the region has no legitimately dark structure), and validation against cards whose line
count is known independently, e.g. by rendering known text and checking the detector recovers the right
count.

## P/T

Calibrated: **size 34.75 (sd 1.55), baseline y=969 (sd 1.11), centred on x=640.5 (sd 0.94)**.

Three failed attempts first, all the same mistake: the search region contained something darker than the
glyphs, so a relative threshold locked onto that instead — first the black card border, then the P/T
box's own bevel, with the ink mask spanning every row and column of the region. Inside the box the
levels are p5=33 for glyphs against p50=207 for the fill, so an **absolute** cut isolates them. Relative
thresholds need a region with no legitimately dark structure in it.

## Flavour text

- **No italic font exists** — not in the repo, not in the `mana-font` package, not on npm. Only MPlantin
  Regular. Flavour text is a synthetic oblique, sheared 0.21 about the baseline so the glyph feet stay
  put. It approximates italic; it is not the real letterforms.
- **The fitter had to become joint.** Oracle and flavour share the text box, so fitting oracle alone
  overfills any card with both — 25 of the 36 hold-out cards. `fit_block` wraps both at a candidate
  size, adds the divider gap, and shrinks until the combined block fits. The previous shrink-to-fit was
  therefore *wrong* for most of the corpus, not merely incomplete.
- `FLAVOUR_GAP = 0.55` line heights above and below the divider is an uncalibrated guess.

## Still not implemented

Set symbol (per set × rarity, needs its own mechanism), bottom lines, and the 1997 frame.

---

# Line detection, and what it revealed

> **Superseded.** The row-mean detector described here was replaced by a dark-pixel count; see
> [Counting dark pixels beats the row mean](#counting-dark-pixels-beats-the-row-mean). The claim below
> that a count-based mask "kept latching onto the bevel" was a property of that first attempt's
> *relative* threshold, not of counting.

## The detector

`lines.py`. Crop strictly inside the text box (y 660–950, x 78–676, clear of the bevel), take the **row
mean**, smooth over 3 rows, and threshold at an **absolute** delta below background.

Two things make it work where the earlier attempt failed:

- **Row mean, not a thresholded pixel count.** The gaps between lines sit reliably at background
  (230–235) while any inked row dips below, so the signal is clean. A count-based mask kept latching onto
  the text box bevel.
- **Absolute delta, not a fraction of the profile span.** The row mean scales with how much of the width
  is inked, so a short final line ("each opponent.") dips only to 196 where full lines reach 127–145. A
  fraction-of-span threshold drops exactly those lines — which is why the first version was always one
  line short.

Validated against renders where the line count is known exactly: **5/7 synthetic cases**, and the two
"failures" were the expectation counting the divider, which legitimately does not register (a 1 px rule
at 55% alpha). Line heights come out 25–30 px, consistent with the font; the broken version reported a
uniform 16 px.

## What it measured on 35 real cards

**The size and lead are correct.** Real line pitch median **37.00** (`real_line_geom.json`), and
37.00 / 1.07 = **34.58** against `ORACLE_MAX = 34.75`. So the earlier contradictory readings (37.12 vs
43) resolve in favour of 37, and those two constants can be trusted.

**The usable width is not the problem.** Real lines start at x=66 and reach x=683, so ~617 px usable
against the renderer's 622 — the renderer is marginally *wider*, which would produce fewer lines.

**The renderer produces too many lines.** Real mean 5.63 vs rendered 6.51, agreeing on only **16 of 35**.
And the real figure *includes* the divider for the 25 flavour cards while the rendered figure does not,
so the true gap is nearer two lines. Wrapping early forces extra lines, which then trips shrink-to-fit
and drops the size — that is the mechanism behind the −2 dB text box.

**Cause not identified.** Width is ruled out, size is ruled out, and the per-line ink width of identified
real lines matches MPlantin at 34.75. Remaining candidates, untested: the inline-symbol width estimate
used by `measure()` (`size*INLINE_R*1.06`) being too generous; a mismatch between wrapping at
`int(round(size))` and drawing at `size`; and word-breaking rules (hyphenation, or how em-dashes and
parenthesised reminder text are broken).

The next concrete step is to take one real card whose line breaks are visible, wrap the same string with
`wrap()`, and diff the break positions word by word. That isolates the cause without further calibration.

# Layout read off the low-res scan

When a low-res scan exists we do not have to reproduce WotC's typesetting at all — the scan already
records the answer. `layout_hint.py` reads the line count, pitch (hence size), block top, oracle/flavour
split and each line's ink extent, and `render(..., hint=...)` uses them instead of shrink-to-fit.

Evaluated by `archive/eval_hint.py`: degrade a card with a high-res scan to the 30a band (485 px wide), read the
hint off the *degraded* copy, and score the rebuild against the original.

| region | blank | computed | from the scan | gain |
|---|---|---|---|---|
| title bar | 12.32 | 13.31 | 13.31 | +0.00 |
| type bar | 14.16 | 15.26 | 15.26 | +0.00 |
| **text box** | 13.09 | 11.14 | **11.47** | **+0.33** |
| outer frame | 14.15 | 13.24 | 13.41 | +0.17 |

Text box: better on 25/36, median +0.28 dB, worst −0.43, best +1.19. Rendered line count matches the
hint on **36/36**. [figures/hint-textbox-compare.png](figures/hint-textbox-compare.png) shows real / low-res input /
computed / hint side by side — Mighty Leap's flavour text is 2 lines on the real card, computed layout
gives 3, the hint gives 2; Sudden Substitution's first three breaks match the real card exactly.

The text box is still 1.6 dB *below* the blank template. Drawing text where the real card has text
remains worse than drawing nothing, per PSNR, and that is unresolved — see
[Why the text box is negative](#why-the-text-box-is-negative).

## Counting dark pixels beats the row mean

A row **mean** is diluted by the row's background pixels, so a short line's dip is proportional to its
inked width — which is why the mean-based detector needed a hand-tuned absolute threshold and still
missed short final lines. A **count** of pixels below a brightness cut is proportional to the ink
itself, so a three-word line registers as clearly as a full one.

The cut is set from the box's own levels, `bg − 0.45·(bg − ink)`, so it adapts to a blurred scan where
the darkest ink is lighter. Absolute cuts and fractions of the profile span both failed earlier; a cut
relative to the *region's* endpoints is what works.

| | synthetic cases | sharp vs blurred, 36 cards |
|---|---|---|
| row mean | 5/7 | 31/36 identical |
| **dark-pixel count** | **6/6** | **35/36 identical, 36/36 within one** |

### Sharp-vs-blurred agreement is not correctness

The first count-based version scored **34/36** on agreement and 6/6 synthetic, and was still badly
broken: `GAP = 4` allowed four blank rows inside one line, but consecutive lines on a real 2015 scan are
separated by only **three** fully blank rows. So it merged whole paragraphs into one run — a five-line
block came back as `n=1` with a 227 px "pitch", hence `size=209`. Sharp and blurred scans merge
*identically*, so the agreement check could never see it. It only showed up when the sizes reached the
renderer. `GAP = 1` now, and it must stay below 3.

Synthetic renders did not catch it either, because the renderer's own leading is looser than a real
card's — the very thing the hint exists to correct.

## Pitch comes from the consecutive lines only

`median(diff(tops))` is wrong. A paragraph gap or the flavour divider only ever makes a diff *bigger*,
so on a card with few lines and one divider the median lands between the two clusters: Mystic Gate read
pitch 45 where the truth is 37, giving `size=41` instead of 34. `estimate_pitch` takes the cluster
around the *minimum* diff instead — those are the genuinely adjacent lines.

The same gap structure gives the oracle/flavour split for free: within a paragraph gaps run 3–6 px,
paragraph breaks 9–25, and the flavour divider 31–42, so the largest gap is the divider.

## The line count is a global constraint, so it needs a global fit

`break_to_widths` was greedy: it walked the measured widths choosing the locally best word count for
each. An early overshoot was never recoverable and the leftover words went onto an extra final line.
That fired on **13 of 13** cards — every render came out exactly one line too long, and the renderer
matched the hint's line count on only 16/36.

`break_exact` replaces it with a DP over (word index, line index) that minimises total squared width
error subject to using *exactly* `len(widths)` lines: `D[t][j] = min_i D[t-1][i] + cost(i, j, t-1)`.
Line measurements are memoised per (i, j), so it is ~n²/2 measures per card. Line count agreement went
16/36 → **36/36**.

Two smaller fixes came with it. Oracle and flavour are now broken against their **own slices** of the
width list — breaking them jointly and then re-breaking the oracle alone to locate the split cannot
work, because the second run sees the full width list and its line count need not agree with where the
oracle ended in the joint run. And a hint whose size falls outside 24–38 is rejected: basic lands have
only parenthetical reminder text, and the detector locks onto the large watermark symbol instead,
reading size 45 where every genuine card in the set reads 27–35.

### Rejected: fitting the size to the measured widths

There are 4–8 width measurements per card but only one pitch estimate, so fitting the size to the widths
looked strictly better. It measured **worse** — +0.26 dB vs +0.33, better on 21/36 vs 24/36 — because
the objective is degenerate: a smaller size narrows every candidate line, so the breaker packs more
words per line and reports a lower width error. Nothing anchors the scale. The pitch measures size
directly and cannot be gamed that way. `SIZE_SEARCH = 0`.

## Typographic quotes

Scryfall stores straight ASCII quotes; printed cards set typographic ones. Not cosmetic — MPlantin's
curly forms are much wider (apostrophe 9.92 vs 6.13 px at size 34, double quote 17.34 vs 13.88), so the
straight forms mismeasure every line containing one and move the break. Worth +0.02 dB on both paths;
kept because it is unambiguously more correct, not for the number.

# No bucket can carry the colour, so take it from the scan

Comparing each real text box's 80th-percentile colour against the template it was assigned turned up
three separate colour defects — and one mechanism fixes all three.

- **Watermarks.** 6.3% of 2015 normal-layout cards carry one (guild, college, faction, set). It is a
  large smooth wash over the whole text box, and no bucket template can supply it. Dovin's Dismissal is
  the example: it is a real gold multicolour card and the gold bucket is **correct** (its title bar
  measures gold, `[206 182 132]` → `[228 202 157]` left to right), but `watermark: azorius` makes its
  text box a cool white→blue gradient, `[245 246 251]` → `[228 236 254]`, against the template's warm
  `[233 231 227]`. Read as a red tint, and initially misdiagnosed as a bucket-colour bug.
- **Two-colour lands.** Mystic Gate and Floodfarm Verge land in `land_none_stamp` at colour distance
  55–57. Filter and Verge lands have empty `colors` but a two-colour frame, so bucketing on that field
  puts them on the plain land frame.
- **Templates run dark.** Median colour distance over the remaining cards is 10.4, every template
  darker than its card in all three channels — text-box ink pulling the merge median down.

A watermark, a two-colour frame wash and a colour cast are all almost pure **low frequency**, which is
exactly what survives downsampling. So in the low-res-scan case none of them needs an asset or a new
bucket dimension: blur the scan hard enough to erase the rules text (`BLUR = 24`), blur the template the
same way, and add the difference. Structure stays with the template, colour comes from the scan
(`watermark.py`). This is the same split already used for the 30a art transplant.

| region | blank | computed | from the scan | + low-freq colour |
|---|---|---|---|---|
| title bar | 12.32 | 13.31 | 13.31 | **13.82** |
| type bar | 14.16 | 15.26 | 15.26 | **16.68** |
| text box | 13.09 | 11.14 | 11.47 | **11.80** |
| outer frame | 14.15 | 13.24 | 13.41 | **13.74** |

Better on 35–36 of 36 cards in every region. Text box against the computed baseline: better on 34/36,
median **+0.60 dB**, best +2.90. It fixes the watermark (+0.51), both mis-bucketed lands (+0.83, +0.91)
and Plains (+3.30) without any of them being handled as a special case.
See [figures/lowf-colour-compare.png](figures/lowf-colour-compare.png).

**This only works for case 2** — rebuilding a card that has a low-res scan. Building from scratch still
needs the watermark as an asset and the land buckets fixed.

## Two bugs this exposed, not yet fixed

- **Paragraph breaks are lost in the hint path.** `break_blocks` joins oracle paragraphs with
  `replace("\n", " ")`, so a two-ability card reflows across the boundary — visible on Mystic Gate,
  where the second ability runs onto the first line. Each paragraph needs its own contiguous slice of
  the width list; the gap structure already distinguishes paragraph breaks (9–25 px) from line
  breaks (3–6).
- **Scryfall oracle text is not printed text.** Misdirection prints "pay Misdirection's mana cost";
  `oracle_text` says "pay this spell's mana cost". `printed_text` should be preferred when present.

## Files

- `lines.py` — dark-pixel-count line detector
- `layout_hint.py` — `read_layout`, `estimate_pitch`, `break_exact`, `break_blocks`, `plausible`
- `archive/eval_hint.py` — computed vs hint over the hold-out set; writes `archive/eval_hint.json`
- `archive/hint_linecount.py` — checks rendered line count against the hint

# Perceptual agreement, where PSNR misleads

Numeric agreement is not the goal, and for a text region PSNR actively points the wrong way.

**Every aggregate metric prefers a blank text box to a good render.** PSNR 12.59 blank vs 11.28
rendered, and SSIM 0.529 vs 0.409 — so this is not a PSNR quirk, it is what any whole-region average
does. A blank box matches the real card perfectly across the large majority of its area that is
background, while a render adds a small error nearly everywhere. Squared error punishes a glyph a few
px out of place more than it rewards the glyph existing. A blank box has no rules text at all and is
plainly wrong to a human; it wins on both metrics. **These aggregates cannot be used to judge text
rendering, only to catch regressions in the frame.**

`archive/perceptual.py` adds SSIM (self-contained; there is no skimage/scipy in this env) and an ink-mask IoU,
which cannot be gamed by drawing nothing. On ink IoU the from-scan render does beat blank, 22/36.

Perceptual scores must be taken on the box **interior**, not the region used for PSNR: that includes
the box's dark bevel, and a relative ink threshold latches onto it rather than the text — an empty
template scored ink-IoU 0.242, the bevel matching itself. That is the sixth time in this project a
relative threshold has found frame structure instead of the thing being measured (name calibration, P/T
search, line extents, art strip, `find_lines`, here).

## The low-frequency transfer was leaking real text

Caught by the same metric: a supposedly blank template scored ink-IoU 0.271. `transfer` was blurring
straight **through** the rules text, so it copied the text's own low-frequency footprint into the
template — a paragraph is a large dark region and survives any radius that still preserves a watermark.
That inflated the baseline and, perceptually worse, laid a faint dark wash under the rendered glyphs.

Fixed with a normalised convolution: build the ink mask on the scan, dilate it by 7 px to catch
antialiased edges, and lowpass `scan·w / w`. This scores **1.2 dB worse** on PSNR (12.63 → 12.59 blank,
11.80 → 11.30 rendered) because the leak was helping the metric. Kept anyway — at 2× the masked version
is visibly cleaner, with less muddy wash and a smoother gradient
([figures/lowf-textleak-compare.png](figures/lowf-textleak-compare.png)). The metric was wrong, not the image.

## De-ghosting the text box

The residue is readable at 2x, worst in the land buckets where oracle text is repetitive
(`{T}: Add {W}.`) and therefore lands in the same place donor after donor. Erasing it entirely is worth
only **+0.03 dB**, so it is invisible to the score and still worth fixing -- it was noticed by eye.

`deghost_textbox`: per pixel, drop every donor sample carrying ink, then take the **mean** of the rest.
Mean and not median because ink is already excluded, so there is nothing left for a median to be robust
against, and with ~30 clean samples the mean's variance is `sigma^2/n` against the median's
`~1.57 sigma^2/n`.

| bucket | plain median | first attempt | current | %>8 levels |
|---|---|---|---|---|
| `land / none / stamped` | 2.10 | 0.85 | **0.83** | 0.40 |
| `land / none / plain` | 2.09 | 0.97 | **0.75** | 0.39 |
| `multicolor / pt / plain` | 1.57 | 0.94 | **0.81** | 0.71 |
| `artifact / pt / plain` | 1.55 | **1.20** | 1.21 | 1.07 |
| `R / pt / stamped` | 1.52 | 1.09 | **1.06** | 0.47 |
| `artifact / none / stamped` | 1.23 | **0.91** | 0.93 | 0.46 |
| `multicolor / none / stamped` | 1.08 | 0.80 | **0.59** | 0.07 |
| `U / none / plain` | 0.43 | 0.36 | **0.27** | 0.00 |
| **median** | **1.54** | 0.93 | **0.82** | |

### Catching the halo, and why four attempts failed first

At 4 sigma the words were still legible in the land buckets. The residual turned out to be a coherent
**~1 level darkening of whole text bands**, not of glyph strokes: pixels with 20-28 clean donors average
1.47 levels of residual against 0.44 at 32-41, and the 20-32 band contributes two thirds of the total.
The clean-donor-count map is itself text-shaped ([figures/ghost-residual-map.png](figures/ghost-residual-map.png)).
That is the soft halo around every glyph -- 2-8 levels deep, far under a 31-level threshold, present in
~30% of donors at a given pixel, so the mean is pulled down by about `h*k/n`.

Four targeted attacks all made it worse, and all by the same mechanism -- each one raises the exclusion
rate, and exclusion is never neutral:

| attempt | result on `land/none/stamped` | why |
|---|---|---|
| inpaint the starved pixels instead of falling back to a percentile | 0.83 -> 0.81 | starved pixels are only 0.10% of the box and 7.5% of the residual |
| smooth the donor before masking, to shrink sigma | 0.83 -> 1.39 | shallows the ink as much as the noise |
| dilate the ink mask by 3-9 px | 0.83 -> 1.55 | expands blindly into clean area; the smooth inpaint fill then adds band structure of its own |
| regress out the discard fraction as a selection-bias term | 0.83 -> 0.82 | the fitted coefficient is **negative**, so the bias is not the mechanism |

What does work is **hysteresis**: seed at 4 sigma, then grow only into *connected* pixels above 1 sigma.
A halo is spatially coherent and touches a stroke; an isolated texture dip has no strong neighbour, so
unlike dilation it is never picked up. Followed by `destripe`, which removes band structure finer than
30 rows along rows and then columns -- the box's real gradient is smooth, so a 1-level text-line pattern
cannot be part of it.

| bucket | band-sd, plain median | 4 sigma only | hysteresis + destripe |
|---|---|---|---|
| `land / none / stamped` | 2.54 | 0.84 | **0.65** |
| `land / none / plain` | | 0.35 | **0.18** |
| `artifact / pt / plain` | | 1.52 | **1.28** |
| `multicolor / pt / plain` | | 1.83 | **1.62** |
| `U / none / plain` | | 0.16 | **0.11** |
| `multicolor / none / stamped` | | **0.64** | 0.76 |
| median over 8 | | 1.18 | **1.02** |

Improves 7 of 8 buckets. On `land/none/stamped` the words are no longer legible at 2x -- what remains
reads as mottled parchment ([figures/deghost-compare.png](figures/deghost-compare.png)).

**`ghost_mean` says this is worse** (0.83 -> 1.40) and it is wrong: it counts the mottled texture that
replaces the words. `band-sd` ranks it best, which is the case it was built for. The candidates were
compared as images ([figures/ghost-candidates.png](figures/ghost-candidates.png)) because neither scalar could be
trusted to arbitrate -- see the section above.

Two honest caveats: `multicolor/none/stamped` regressed 18%, and heavier exclusion shifts the box's
colour balance slightly, which the scan's low-frequency transfer corrects in the low-res case but not
when building from scratch.

### The ghost numbers do not rank the buckets correctly

[figures/textbox-all-buckets.png](figures/textbox-all-buckets.png) is the de-ghosted text box of all 21 templates at
1x, and it contradicts the table above. **`artifact/pt/plain`, worst on the metric at 1.21, is one of
the cleanest** -- no readable text at all. Its box is a mottled, scratched metallic parchment, and the
metric counts any darkening below a local mean, so it scores genuine texture as ghost.

By eye the worst are `land/none/plain` (readable words plus a watermark ring), `land/none/stamped` and
`multicolor/none/stamped` -- which the metric ranks 0.75, 0.83 and 0.59, i.e. *better* than average.

A second metric that averages the residual along each row first, to exploit text being banded at the
line pitch, fails the other way: it measures how concentrated the residue is rather than how much there
is. Creature buckets have short oracle text, so their residue occupies few rows and spikes the profile
(every `_pt_` bucket ranks worst while looking clean); land text fills the box, so its residue spreads
evenly and `land/none/plain` ranks near best. The two measures correlate only +0.43.

Both live in `archive/ghost_metric.py` with those limits recorded. Use either to detect change **within** a
bucket; do not rank buckets by them. Per-bucket images are the source of truth --
`vis_deghost.py <slug> <card>` renders the before/after for any one of them, e.g.
[figures/deghost-artifact_pt_plain.png](figures/deghost-artifact_pt_plain.png).

That also means the remaining work is narrower than the table suggested: it is the three land and
multicolor buckets whose oracle text is repetitive enough to survive, not the artifact buckets.

### Everything depends on the "is this donor inked here" test

Both halves of that test were wrong at first, and each was wrong in a way the aggregate numbers hid.
[figures/inkmask-compare.png](figures/inkmask-compare.png) is the diagnostic that settled it: overlay the mask on the
donor and look.

**The background must not be estimated by blurring the donor.** A 24 px Gaussian blurs straight *through*
the text, and a text line is a large dark region, so the "background" sinks 23 levels on average and 32
at ink pixels -- exactly in the rows that contain text. `_bg_surface` fits a low-order polynomial
surface to the donor's brighter pixels instead: enough freedom to follow the box's own gradient, far too
little to follow a glyph, and text and watermarks are kept out of the fit entirely. Two intermediate
attempts also failed: a per-row high percentile cannot represent a horizontal gradient (Mystic Gate runs
gold to blue across the box, so a row constant flags the darker half of every row as ink), and a
two-pass normalised convolution inherits that error in pass 1 and compounds it in pass 2.

**The threshold must scale with the parchment texture, not be an absolute delta.** With an accurate
background, the old `delta = 10` flagged roughly 30% of *pure background* as ink, because the texture's
sd is 5-7 levels. That keeps only the bright half of the texture at every pixel, and since the exclusion
rate varies with the text, it puts text-correlated structure straight back in. This is why a **more
accurate background initially scored worse** -- ghost 1.56 against 0.85 -- and why sweeping delta over
2-14 could never find the answer. `_ink_mask` now cuts at `TEXTBOX_K = 4` sigma below the surface, with
sigma the donor's own texture spread from the MAD of its shallow residuals. It self-tunes: about 35
levels on the noisy land scans, 8.7 on the clean blue ones. Ink cores and watermarks sit 40+ levels
down, texture within 3 sigma, so the separation is clean.

The donor histogram shows why that separation exists at all: background 191-222, watermark 148-180, ink
core below 140.

### Rejected: jittering donors before the merge

Offsetting each donor inside the text box so glyph positions decorrelate looks like it should work. It
cannot, and the reason is worth keeping: jitter changes *which* donors carry ink at a pixel but not the
*fraction* that do, and an order statistic depends only on that fraction. It equalises coverage across
pixels rather than reducing it. Measured 2.35 → 1.91 at best, plateauing at ±(12, 20) px and worsening
beyond.

### Not the cause of the negative text box

Replacing the interior with a blurred copy of itself — a diagnostic that removes the ghost completely —
moved the blank-vs-rendered delta from −2.06 to −1.97 dB, and rendered still lost on 36/36. So the
ghost is **not** why rendering text scores below rendering nothing. That remains unexplained, and per
the above it may not be a real defect at all.

# Synthesising the text box instead of cleaning it (the #608 approach)

[PR #608](https://github.com/jbylund/sylvan_librarian/pull/608) established that a card's frame is
characterised by a **left tint and a right tint** — a horizontal gradient reproduces it, and the
left/right split gives dual lands and hybrids a real two-colour ramp. It even records the caveat that a
single tint "washes out pale-text-box frames", which is exactly the region fought over above.

Applying that to the text box removes **both** remaining donor-merge defects by construction, because
neither can exist in a surface that is smooth by definition:

- **no ghost** — no donor's text is ever averaged in;
- **no vertical striping** — which came from oracle text being left-aligned: lines end at different x, so
  the donor exclusion rate falls off to the right and any bias from exclusion varies with x. The
  `destripe` column pass was not the cause; it *reduced* col-sd 0.64 → 0.55, and striping was present
  with no destriping at all (0.66).

`gradient_fill.py` fits a low-order surface (quadratic in x, linear in y) to the scan's non-text pixels —
`TINT_KEEP_Q = 60`, so glyphs and watermarks stay out of the fit.

| metric, text box | donor merge | gradient fill |
|---|---|---|
| PSNR (dB) | 11.175 | 11.208 |
| SSIM | 0.407 | 0.409 |
| band-sd (row ghost) | 1.253 | **0.146** |
| col-sd (vertical stripes) | 0.815 | **0.085** |

Both defects fall ~90% at **no numeric cost**, and it discards the masked mean, the hysteresis mask, the
destripe passes and the percentile fallback — all of the machinery above. See
[figures/gradient-fill-compare.png](figures/gradient-fill-compare.png).

## What it costs: the mid-scale mottling

Measured over **non-ink pixels only** — measuring the whole box captures the rules text and reports a
meaningless 30+ levels of "texture":

| source | fine <1.5px | mid 1.5-12px | coarse 12-40px |
|---|---|---|---|
| real high-res | 0.96 | **7.03** | 5.43 |
| donor merge | 1.14 (119%) | 2.31 (33%) | 3.19 (59%) |
| gradient fill | 0.76 (79%) | **0.41 (6%)** | 0.19 (4%) |

The fill keeps the fine grain but loses the mid-scale mottling that dominates what the eye reads as
parchment, which is why it looks flat next to a real box — worst on the artifact buckets, whose boxes are
heavily scratched metal. `grain_from` at `GRAIN_R = 1.2` contributes nothing visible; it lifts only the
fine band, which was never the deficit. The donor merge cannot supply the mid band either, because
averaging 40 donors destroys each one's individual mottling — its 33% is substantially ghost.

**Concrete next step:** take the mid band from the low-res scan's *inter-line gaps*. A 485 px scan still
resolves features of ~2.3 px at full scale, so the mottling survives there; the gaps are genuine clean
parchment, and the texture can be extended from them into the text bands.

## Regression found here: never mask ink over the whole card

`transfer(mask_ink=True)` was being applied to the **entire card**, not just a text region. The mask then
catches every dark frame element — borders, bars, rules — so the normalised convolution has almost no
valid samples there and the low-frequency estimate is garbage:

| region | no ink mask | mask whole card |
|---|---|---|
| title bar | 14.28 | 10.59 |
| type bar | 16.42 | 11.26 |
| outer frame | 14.83 | **8.15** |

It cost 4–7 dB on three of four regions and went unnoticed for two rounds because only the text-box row
of the table was being read. `mask_ink` now defaults to False and is documented as text-region-only. With
the whole-card pass unmasked and the gradient fill owning the box:

| region | blank | computed | from scan | gain |
|---|---|---|---|---|
| title bar | 12.29 | 13.31 | **13.81** | +0.49 |
| type bar | 14.33 | 15.46 | **16.71** | +1.26 |
| text box | 12.69 | 10.95 | **11.24** | +0.29 |
| outer frame | 13.80 | 13.03 | **13.31** | +0.28 |

## Is the gradient aligned, and is the transition sharp enough?

Measured directly (`archive/tint_profile.py`): take each real card's per-column median over **non-ink** pixels,
then fit `c(x) = a + b*tanh((x - x0)/w)` by grid search over `x0` and `w`.

| dimension | finding |
|---|---|
| **position** | x0 = **0.50-0.55** of box width on every card with a real gradient, sd 0.02 |
| **sharpness** | w = **32 px** on a 598 px box, so the step spans ~11% of the width. Swept: 24 -> rms 1.96, 32 -> 1.74, 48 -> 2.04 |
| **amplitude** | varies enormously: lands **117.5** levels, two-colour 20-31, mono **1.6** |

So **centred is correct** — #608 lists "gradient transition is centered rather than at the card's true
split position" as an accepted compromise, and for the text box it turns out not to be a compromise at
all. But **the first fill was far too soft**: a quadratic in x stretched over the whole box cannot make a
step spanning 11% of it, so it necessarily smears one.

Only **5 of 36** cards have any gradient. That settles which parameters are per-card and which are
constants: amplitude must be fitted (it ranges 70x), while position and width must be **fixed** —
fitting shape parameters per card is unidentifiable on the 31 flat cards and just fits noise. Which is
exactly #608's model: two colours per card, fixed shape.

Replacing the quadratic with `tanh` at fixed `TINT_X0 = 0.50`, `TINT_W = 32`, plus gentle linear terms.
Rms error of the fill against the real card, over **non-ink pixels** of the box:

| group | quadratic | tanh step |
|---|---|---|
| gradient cards | 11.96 | **9.02** |
| `Floodfarm Verge` (amp 119) | 16.42 | **10.64** |
| `Mystic Gate` (amp 114) | 17.78 | **11.99** |
| flat cards | **5.42** | 5.56 |

25-35% better where there is a gradient, 2.6% worse where there is not — that cost is one lost degree of
x-freedom, and it is the right trade.

**Whole-box PSNR could not see this** (11.239 quad vs 11.099 tanh on the gradient cards, i.e. it preferred
the *worse* fill). Squared error over the whole box is dominated by glyph pixels, which are identical
under both fills, and a smoothly-wrong background can beat a sharp background that is slightly
misplaced. The non-ink rms is the measure that answers the question asked; PSNR is not.

# Cards rendered from the 6-parameter text box

[figures/full-cards-6param.png](figures/full-cards-6param.png) — six cards, printed | low-res input | rebuilt, with the
fitted left/right box tints printed above each. `vis_full_cards.py <names...>` regenerates for any cards.
The art window carries the real high-res artwork, so what is being judged is the frame, bars, text layout
and box fill — not the art.

The tints come out as expected: `Mystic Gate` **#f6e6b8 → #b2cde7** (gold to blue), `Dovin's Dismissal`
#f4f6f9 → #e3eafc (the Azorius watermark, faint), and the mono cards near-identical on both sides.

## Agreement, PSNR against the printed card

| region | blank template | computed layout | from the low-res scan | vs blank | vs computed |
|---|---|---|---|---|---|
| title bar | 12.29 | 13.31 | **13.81** | +1.52 | +0.50 |
| type bar | 14.33 | 15.46 | **16.71** | +2.38 | +1.25 |
| text box | 12.69 | 10.95 | **11.36** | −1.33 | +0.41 |
| outer frame | 13.80 | 13.03 | **13.45** | −0.35 | +0.42 |

Text box better than the computed layout on **27 of 36** cards, median +0.37 dB, best +1.72.

The text box and outer frame still sit below the blank template, and per the section above that comparison
is not meaningful for a text region — PSNR and SSIM both prefer an empty box to a good render, because a
blank matches perfectly over the background that dominates the area. The `vs computed` column is the one
that measures whether reading layout off the scan helps.

## Bug: the box unpacking shadowed the transition centre

`fit_tint` did `y0, y1, x0, x1 = box` while taking the transition centre as a parameter also named `x0`.
The centre therefore became the box's left edge, 60, so `tanh((x - 60*632)/32)` was a constant −1 —
collinear with the ones column, leaving the left/right coefficient unidentifiable. **Every card had been
getting a flat fill.** It was invisible in the aggregate (a flat fill is a fine approximation for the 31
mono cards) and only showed up when the fitted tints were printed per card and Mystic Gate reported
identical left and right despite a 117-level gradient. Fixing it: text box gain +0.22 → **+0.41**, better
on 27/36 rather than 22/36, outer frame +0.23 → +0.42.

A second bug in the same function: the non-text mask used a global brightness percentile, which on a
two-tone box keeps only the brighter side and makes the step unidentifiable for exactly the cards that
have one. It now uses the spatial ink detector. Both are the same class of error as the ones catalogued
above — a threshold or a name silently latching onto the wrong thing.

## New defects the full-card view exposes

- **Italics are missing on parenthetical reminder text.** `Dig Through Time` prints
  "Delve *(Each card you exile…)*" with the parenthetical italic; ours renders it roman. Same for
  `Sudden Substitution`'s "Split second" reminder.
- **Ability words are not italicised.** `Kirtar's Wrath` prints "*Threshold* —" in italic.
- Confirmed still open: no set symbol, bottom lines (collector number, set code, artist, copyright) not
  re-rendered, oracle-vs-printed text (`Juggernaut`/`Guttersnipe` print the card name where `oracle_text`
  says "this creature"), and paragraph breaks lost in the hint path (`Mystic Gate` runs two abilities
  together).

## Two frame elements intrude into the bottom of the text box

The fill was painting over both: the **holo stamp** (y 950-976, x 330-414 from bounds-2015.json) lost its
top 8 rows, and the **P/T box** lost its top 25 rows x 109 cols, which read as the box being
semi-transparent. The P/T box had no measured bounds; taking the luma profile through its centre on 13
creature cards gives interior **y 934-981, x 585-692**, with its dark rule at y=931 and y=982.

Two fixes were tried and rejected, both visible in the image before the third:

- **hard keep-out** of the two rectangles: the template's own colour then sits against the recoloured
  parchment and the keep-out rectangle is plainly visible as a patch.
- **additive recolour** inside them (`t + (fit - lowpass(t))`, to impose the colour while keeping the
  structure): still left a bright rectangle.

What works is simply stopping the fill at **y = 931**, above both. Those rows are left to the whole-card
low-frequency transfer, which recolours them from the same scan while preserving their structure — so the
two regions agree in colour and there is no seam. Nothing is lost: the last text baseline sits well above
931. See [figures/stamp-pt-fix.png](figures/stamp-pt-fix.png).

A faint horizontal tone step remains visible inside the P/T box on some cards. Not chased.

## Hybrid mana symbols render as blank discs

`Merrow Skyswimmer` is `{3}{W/U}{W/U}` and its two hybrid symbols come out as empty pale discs. The cause
is in the CSS parser, not the renderer: `_codepoints()` matches `.ms-X::before {` directly, but mana-font
groups its hybrid rules into comma-separated selector lists —

```
.ms-wu::before, .ms-wb::before, .ms-rw::after, .ms-gw::after, ... { content: "\e600"; }
```

so only the last selector before each `{` is ever captured. The font has **656** `ms-*` classes and we
extract **448**; every hybrid is among the missing.

Rendering them needs three things beyond the parse fix, all specified in the CSS: the disc is a
**diagonal split**, `linear-gradient(135deg, top 50%, bottom 50%)` over the two colours; the glyphs are
two half-size marks (`font-size: 0.55em`) rather than one; and they are offset to opposite corners
(`top:-0.38em, left:0.28em` and `top:0.5em, left:1em`) on a disc 1.3em wide. Phyrexian (`wp`, `bgp`) and
the `{2/W}` forms are in the same group and equally missing.

## The P/T box was ghosting the donors' own numbers

The reported "semi-transparent" P/T box was not transparency — the template's box carried a **legible
ghost of the donor pool's P/T digits** ("3/3", "2/1"), and our digits were drawn on top of it. Digits
share a baseline and cap height across donors, exactly like rules text, so the median preserves them: on
`R/pt/stamp` the row mean drops **47 levels at y=958**, which is the top of the ghost digits, not a
processing step.

Two rounds of fixing the wrong layer preceded this. First the gradient fill was clipped away from the
region, then the template's de-ghosting bound was pulled back to y=931 to stop it destroying the box —
both correct, neither sufficient, because *protecting* the region preserves the ghost that was already
in it. `deghost_pt` now applies the same masked-mean treatment to the box interior
(**y 935-981, x 587-691**), without destriping, since a 46-row box cannot support a 30-row trend.

[figures/pt-deghost.png](figures/pt-deghost.png) — printed | template | rebuilt. The legible "3/3" is gone.

**What remains, honestly:** a faint digit ghost is still readable on some buckets (`Juggernaut` "3/1",
`Merrow Skyswimmer` "3/2"), and the P/T box's *colour* is not corrected from the scan at all — Merrow
Skyswimmer's box renders gold from its multicolour template where the printed card is grey. The gradient
fill stops at y=931 and so never reaches it, and the whole-card low-frequency transfer is too coarse at
24 px to recolour a box that small. The box needs its own two-colour treatment, the same way the text box
got one.

## The P/T box: a lozenge, synthesised, with one colour from the scan

Three corrections to what this doc said a section ago.

**It is not a rectangle.** Traced by flood fill from a seed inside it on 13 creature cards, the right edge
ramps 699 → 703 over rows 934-946, holds, then 703 → 696 over 960-981 — a corner radius of about 8 px.
`pt_mask` cuts those corners off the rectangle. A plain rectangle reached outside the box at all four
corners, which is where the leftover artefacts in the upper right were. Walking outward from the box
centre cannot trace it, because the digits are dark and the walk stops on the first glyph; flood fill goes
around them since they are holes in the component. It does leak left above row ~958: there is no dark rule
between the P/T box and the text box there, as the text box's bottom-right corner is only cut away below
that, so the left edge is left flat and slightly inside.

**A masked mean does not clean it — it inverts the ghost.** Every donor's digits share a baseline and cap
height, so coverage is high; excluding the dark samples biases the survivors bright and "3/3" stayed
legible as an *embossed* ghost. `deghost_pt` instead fits a low-order surface (quadratic in y, linear in
x) to the non-digit interior and replaces it: a smooth surface cannot represent a digit in either
direction. `PT_BEVEL = 5` keeps the fit off the bevel so the box's own shading survives.

**It needs one colour, not two, and the colour must come from the scan.** Measured across 13 creature
cards, the box's left-to-right colour difference is **3.0 levels** median, 13 at worst — against 20-117
for a text box that genuinely has a gradient. So no gradient is warranted. But the *level* cannot come
from the bucket: `Merrow Skyswimmer` is `{3}{W/U}{W/U}`, a hybrid, which prints a grey box while its
`colors` put it in the gold multicolour bucket.

Mean per-channel error of the box colour against the printed card:

| source of the colour | error |
|---|---|
| bucket template | 11.9 levels (worst 16.5) |
| text box's right tint, raw | 28.8 |
| text box's right tint, per-channel calibration fitted across cards | 12.0 |
| **measured off the low-res scan's own P/T box** | **0.8 (worst 2.5), better on 13/13** |

The right-tint hypothesis is directionally sound — the right tint beats the left on 10/13, and calibration
more than halves the raw error, because the box is systematically more saturated than the text box (R
tracks it, G and B sit low). But the box is a large smooth region, so the scan preserves its own colour
almost exactly, and `recolour_pt` uses that: the template supplies shading and bevel, the scan supplies
the level. The offset is applied over the **whole lozenge including the bevel** — applying it only to the
inset interior leaves the bevel at the template's colour, visible as a warm rim on exactly the cards whose
bucket tint is wrong.

See [figures/pt-lozenge.png](figures/pt-lozenge.png) (shape and the embossed ghost) and
[figures/pt-recolour.png](figures/pt-recolour.png) (ghost gone, colour corrected).

**PSNR over the box region reads this as a 0.25 dB regression** and is wrong: the region is dominated by
digit pixels, which never align exactly between our render and the print, so it cannot see a colour fix.
Fourth time in this document an aggregate metric has pointed the wrong way.

### Composite structure over colour, rather than painting into outlines

The right architecture, and it should govern the whole renderer: **structure comes from the bucket at high
resolution** — edges, radii, bevels, rules, all shared within a bucket and all present in the donor merge
— while **colour comes per card from the scan**. Composite the two instead of painting colour into a
traced outline, which is what produced the bounds and radius bugs above.

`pt_alpha` is the compositing form for the P/T box: alpha 1 at the traced edge falling to 0 over
`PT_BAND = 7` px inward. The template supplies the edge, the synthesised surface supplies the interior,
and the ramp removes the seam. The previous hard `PT_BEVEL` inset was a binary switch at a fixed 5 px,
which both clipped the radius and left a step.

**What this does not fix, and cannot from donor pixels: the interior grain.** Texture inside the box over
non-digit pixels, sd by scale band:

| source | fine <1.5px | mid 1.5-8px |
|---|---|---|
| printed card | 2.67 | 9.38 |
| donor merge, raw | 1.06 (40%) | 3.63 (39%) |
| ours | 1.18 (44%) | 4.45 (47%) |

Ours already retains *more* than the raw merge, because the edge band contributes, but both sit near half
the printed card. The merge cannot supply it — averaging 40 donors cancels each one's halftone speckle —
and the low-res scan does not resolve it. It has to be synthesised as noise matched in amplitude and
spectrum, or accepted. This is the same deficit as the text box's mid-band, and the same open question.

`Merrow Skyswimmer` also still reads warm against a grey print. `recolour_pt` fixes the box's level to
within 0.8 levels, but the card is in the **wrong bucket** — `{3}{W/U}{W/U}` is hybrid and prints a
two-tone frame, while its `colors` put it in gold multicolour — so the whole frame is wrong, not just the
box. Bucketing on `colors` alone remains the open defect, as it is for the filter lands.

### The box's outline rule, and why the right edge kept looking wrong

The reported hard vertical transition at the box's right edge was **the dark outline rule going missing**.
Column profile through rows 945-970 on `Goblin Piledriver`: the printed card runs bright interior (~195),
a rule dipping to **84** at x=694, a bright highlight (~207), then the border. The rebuild ran ~205
straight out to the edge with no rule at all.

Three causes, found in sequence, each hidden behind the previous one:

1. **Region too small.** `PT_BOX_IN` stopped at x=702 where the traced lozenge reaches 703, so 1-2 px of
   real box kept the template's colour while everything inside was shifted 10-20 levels — a step by
   construction. Widened to the full measured extent, and the colour offset is now feathered to zero at
   the boundary (`OFFSET_FEATHER = 3`) so it vanishes where the untreated region begins.
2. **Alpha ramped from the outermost pixel**, so alpha at the rule was only 0.29-0.71 and the rule was
   blended most of the way toward the smooth fit. `PT_HOLD = 5` now keeps the template at full weight
   across the rule and bevel before ramping.
3. **The surface fit overshot at the boundary.** Its domain is the interior but it was evaluated out to
   the box edge, where a quadratic extrapolates past anything real — it reached **255** at the right edge
   and flattened the rule to 218. Now clamped to the range of the pixels actually fitted, and composited
   as a cross-fade so the template passes through unchanged where alpha is 1.

Rule depth below the interior, `R/pt/stamp`: printed **110.6**, template **33 -> 82**. Most of it back,
not all.

**Still wrong:** the template's rule sits about **4 px right** of the printed card's (minimum at x=698
against 694) and is shallower. That is a property of the merge itself, not of the compositing — donor
boxes vary slightly in position, so the median smears a 2-3 px rule. Deriving the rule's position per
bucket and re-rendering it, rather than inheriting it from the median, is the obvious next step.

This edge took four attempts, each revealing the next cause. The architecture — structure from the bucket
at high resolution, colour per card from the scan — held up throughout; every failure was in how the
boundary between the two was handled.

### Yes, donors are aligned — and two claims here were wrong

`aligned_stack` registers every donor by **phase correlation against `ANCHOR`**, the left border strip
(`y 140-900, x 16-50`) — pure frame on every card. One translation per donor, no scale, no rotation.

Two things this document asserted about that, both wrong:

- **"Residual scatter at the P/T box is sd 2.34 px."** It is **sd 0.92**. The 2.34 came from measuring the
  rule's position with a search window that clipped it, so `argmin` sometimes landed on a different
  feature. The same window-too-narrow error that produced the bogus 58%-outside-the-lozenge figure.
- **"Scans differ slightly in scale, so one translation cannot register both corners."** They do not
  differ. Every donor arrives from the CDN at exactly **745x1040**, so scale is identical by construction.
  The supporting measurement — implied card width spanning 683-687 px — was two edge detectors of sd ~0.5
  px each, giving a combined width sd of 0.73: exactly their own noise, evidence of nothing.

So the shallow, offset P/T rule was **never an alignment problem**. It was `PT_HOLD = 5` leaving the rule
inside the alpha ramp; at 12 the rule comes back to **97% of the printed depth with 0 px offset**.

### Walking in from the border is the right primitive, for bounds rather than alignment

Detecting the frame edge by walking inward from each side until the value leaves the consensus border
colour, sampled at 9 positions per side:

| landmark | sd across 40 donors |
|---|---|
| left x | **0.50** |
| right x | **0.53** |
| top y | **0.56** |
| bottom y | 7.99 (unreliable — the copyright line sits near the border) |

The border colour is trivially identifiable as expected: median 20, range 0-21 on black-bordered cards.
Sub-pixel on three sides, against sd 12.22 for the ad-hoc edge detector used earlier in this work.

It buys **nothing for alignment** here (P/T rule scatter 0.91 against the current 0.92) because scale is
already fixed and translation is already handled. But it is the right primitive for the problem that has
actually caused most of the defects in this document: **bounds**. Almost every visible artefact traced
back to a hand-measured rectangle being a few px wrong — the text box reaching into the stamp and P/T box,
`PT_BOX_IN` stopping 11 px short on the right, the lozenge treated as a rectangle, search windows clipping
the feature being measured. A border-relative walk gives those bounds to sub-pixel precision from the
image instead of from a constant someone typed.

Which is the same conclusion as the boundary handling: one measured, shared implementation of "where does
this region begin and end", used by the text box, the P/T box and the bars alike, instead of per-region
constants each wrong in their own way.

# 30a end to end, on real low-res scans

The first run against the actual target rather than a simulation of it. `rebuild_a30.py` takes a card's own
low-res CDN scan plus its bucket template and rebuilds the frame, bars, boxes and text.
[figures/a30-rebuilt.png](figures/a30-rebuilt.png) — low-res input beside rebuilt, eight cards.

## Where the addressable problem actually is

| | count |
|---|---|
| low-res or worse, whole corpus | 7,620 of 116,234 (6.6%) |
| of those, **2015 frame** | **5,689 (75%)** |
| 30a | 594 — exactly half 1997 frame, half 2015 |
| top sets | `prm` 1,697, `30a` 594, `ltr` 465, `ltc` 432 |

So the 2015 calibration already covers three quarters of the addressable corpus, and 30a is 8% of it.
Doing the 1997 frame next would have been the wrong order.

Coverage of the buckets we support (5 colours + gold + land + artifact) is **95.7%** of low-res 2015
printings and **96.6%** of 30a's 2015 half; the gaps are two-colour lands (3.4%) and hybrids (0.9%).

## Real low-res input behaves like the simulation

Every measurement before this used a high-res scan degraded by Lanczos down-and-up at 485 px. Scryfall's
lowres source is ~488 px, so the simulation was well chosen, and the layout reader transfers:

- read a text block on **27 of 32** cards
- pitch median **36.0**, range 32-39, against 35-37 on the high-res hold-out
- size median 33, range 29-36, **none** outside the plausible 24-38 band
- where the hint and our shrink-to-fit disagree the hint is closer to the card: Mesa Pegasus reads 5 lines
  against the fitter's 10

The 5 failures are all minimal-text cards; `Mox Sapphire` has no rules text at all, but `Thoughtlace`,
`Chaoslace` and `Tsunami` do, and the detector gives up when the box holds too little ink for its adaptive
threshold.

## 30a needed 7 more templates, and does have holo stamps

30a is 89 common / 95 uncommon / 113 rare, and **rares are stamped** — stamp-region sd 56.9 on rares
against 92.7 on commons and uncommons. An initial reading of "30a has no stamp" came from sampling the
first four cards, all non-rare. The existing rarity-based stamp rule therefore applies unchanged, which
splits 297 cards over 26 buckets; 7 had no template and `build_a30_templates.py` builds them. Coverage of
30a's 2015 half is now **297/297**.

## `oracle_text` is not what these cards printed

The dominant defect in the first run: rules text overflowing the box and getting clipped. 30a reprints
Alpha-era cards, so the gap between current oracle text and what is on the card is large.

`printed_text` is not an option: present on **0 of 297** 30a cards and 29 of 5,689 low-res 2015 printings.
So `text_variants` reconstructs it, and the choice of variant is made two different ways depending on what
kind of evidence exists:

- **Reminder text and keyword joining — decided by the scan.** These genuinely vary per card. Forced into
  the measured line count, the full text overflowed the box on **7 of 31** 30a cards, worst line 2,829 px
  against a 622 px box. The variant whose line widths best match the ones measured on the scan wins, using
  the cost `break_exact` already returns.
- **The card-name substitution — decided by the date.** WotC moved from naming the card to "this creature"
  in 2023, so every earlier printing shows its own name. This cannot be selected by fit: on 30a both
  readings fit the measured layout, and a fits-first rule silently kept the wrong one. `SELF_REF_ERA`
  gates it. 822 of the 5,689 low-res 2015 printings need it.

Seven of the eight sample cards now match their printed text exactly, including `Sengir Vampire`
("by Sengir Vampire ... on Sengir Vampire"), `Force of Nature`, `Howling Mine` and `Frozen Shade`.

### Three bugs this uncovered

- **Overflow was a soft penalty in the DP.** At 40x it could still be outweighed by the width-match term:
  with a measured target of 607 px on a 622 px box, adding a word jumps from 570 to ~640 and 640 is the
  closer match. A post-hoc reject then discarded the entire layout for a 2% overrun. Overflow is now
  `inf` inside `break_exact`, so the DP returns the best non-overflowing layout instead.
- **Variants applied only on the hint path.** Whenever a hint was rejected the fallback rendered the *raw*
  oracle text — "This creature gets +1/+1" against the printed "Frozen Shade gets +1/+1". What a card
  printed does not depend on where its layout came from, so the reconstruction now happens once, before
  either path.
- **The line detector fuses tightly-set lines.** A descender meeting the next ascender leaves no blank row,
  so `find_lines` returned one run of 54 px against ~26 for its neighbours on Frozen Shade's poem flavour.
  Not cosmetic: the hint then reported 4 flavour lines where the card prints 5, the text could not be
  broken that few times without overflowing, and the hint was rejected. `_split_tall` divides runs that
  are more than 1.45 median heights.

## Still open

- **`White Knight` finds 4 flavour lines where the card prints 6** — the two below y=868 are missed
  entirely, with no tall run to split. In the detector, not the variants; undiagnosed.
- Set symbol and the bottom lines (collector number, set code, artist, copyright) are still not rendered;
  both are visible in every comparison above.
- Two-colour lands and hybrids stay on the wrong frame — 4.3% of the low-res corpus, deliberately punted.

## The horizontal band across the text box: destripe was no longer needed

Reported as "a horizontal shading line through the text box at about the height of the P/T box". Real, on
every card, and self-inflicted.

**Cause.** Any region-limited operation that changes a *level* is a step at its own boundary, and these
boundaries run the full width of the text box, so they read as a line. `destripe` derives a per-row
correction from each row's mean across the whole box width; with `TEXTBOX_IN` reaching y=958 the rows from
934 down included the bright P/T box, so their means sat higher and the correction subtracted more from
those rows **across the entire card**. Worst row step, template row means over x 90-560:

| | with destripe, bound 958 | bound 931 | destripe removed | + feathered edge |
|---|---|---|---|---|
| creature buckets | 10.11 | 11.01 | 3.42 | **0.59** |
| non-creature buckets | 0.17 | 4.31 | 2.87 | **0.46** |

Moving the bound to 931 made it *worse*, which is the diagnostic: it does not matter where the boundary
is, only that a level changes across it.

**destripe is obsolete.** It existed to remove band-level ghost from the merged text box, but the gradient
fill now *replaces* that interior with a surface synthesised from the scan, which cannot carry ghost at
all. Its only remaining effect was its own boundary. Removed (kept in the module; it is still the right
tool if a region's own pixels are ever the final output). Ghost rose from band-sd 1.02 to 1.49, which no
longer reaches the output.

The two remaining region edges -- the de-ghosting's bottom edge and the fill's -- are now **feathered**
over 30 rows rather than cut. Rebuilt cards now step no more than their own low-res input does:

| card | rebuilt | low-res input |
|---|---|---|
| Mahamoti Djinn | 1.50 | 1.06 |
| Birds of Paradise | 0.57 | 0.40 |
| Royal Assassin | 0.63 | 0.61 |
| Howling Mine | 0.48 | 0.33 |

This is the fourth boundary artefact in this document with the same cause, and the reason the bounds
refactor is worth doing: a level change confined to a region needs a feathered edge, once, everywhere.

## Found: the P/T box ghost was my own regression

Reported as "I can almost make out a 2 behind the green /1". Correct, and the cause was a step I dropped
when rewriting `deghost_pt`: it seeded from a plain `np.median` of the donors, which preserves the digits at
full strength -- every donor's sit on a shared baseline -- and the alpha band then kept exactly that. The
surface fit only cleans where alpha < 1.

Why alpha covers the digits at all is a genuine geometry conflict. Digit ink measured on 13 high-res
creatures occupies **y 938-969, x 614-693**, so its clearance from the box edges is top **5 px**, right
**10 px**, bottom 13, left 33 -- while `PT_HOLD = 12` holds the template at full weight within 12 px of
every edge, to stop the box's outline rule washing out. The rule sits 7-11 px in from the ends, so:

- **distance cannot separate them** -- the rule and the digits' right edge are at the same depth;
- **magnitude cannot either** -- the ghost's p95 deviation from the fit is 134-178 against the rule band's
  p75 of 81-95.

So the ghost has to be gone *before* blending. The masked mean is restored, and the digit-area residual
falls from a legible ghost to **median 0.82, worst 1.76**. `Birds of Paradise` and `Royal Assassin`
templates are now clean by eye ([figures/a30-pt-ghost.png](figures/a30-pt-ghost.png), middle column).

### Also removed: relocal()

Re-registering the donor stack on the P/T box's own surround tightened the rule's scatter from sd 0.92 to
0.79 px. But it registers the box against a different reference than the surrounding frame, which uses the
left border strip, so the box sat a couple of px off its own frame -- a visible notch at the box's top-left
and an overhang at the right. A seam costs far more than 0.13 px of scatter buys.

## Still open on the P/T box

`U_pt_stamp` still shows more residue than the other creature buckets -- faint marks mid-box and a row of
text-like specks near the bottom, visible on `Mahamoti Djinn` in the middle column. Undiagnosed.

Two hypotheses about digit *placement* were measured and both rejected, so placement is not the issue:
ink centroid ours against the card's over five 30a creatures is **dx -0.4 px, dy -1.3 px**; and a size
check was **invalid** -- a relative threshold over the box window returned exactly 115 x 44, the window's
own size, for all five cards, because it caught the box's dark rules instead of the digits. Any further
measurement here needs a window strictly inside the box interior, clear of both rules.

# The bounds/boundary refactor

`regions.py` replaces the per-region code that had accumulated in `build_templates.py` and
`gradient_fill.py`. Both the text box and the P/T box now go through one implementation.

A region is a measured box, a corner radius, per-axis insets that keep paint off the rules and bevels, and
a per-edge feather. Painting is always *fit a surface to the scan and blend*, never clean-in-place. The
four failure modes it exists to prevent, each of which recurred at least twice:

1. **Bounds a few px wrong** — the text box fill reached into the holo stamp (8 rows x 84 cols) and the P/T
   box (25 x 109); `PT_BOX_IN` stopped 11 px short on the right, which was the "upper right artefacts".
2. **Rectangles for rounded shapes** — the P/T box is a lozenge, ~8 px radius, so a rectangle overhangs at
   all four corners. **Not every region is rounded**: `radius=0` is a plain rectangle, which the text box is.
3. **Hard edges between differently-derived signals** — a level change confined to a region is a step at
   its own boundary, and these boundaries span whole frame elements.
4. **Cleaning instead of replacing** — excluding donors' ink biases the survivors bright, so a cleaned
   region grows a phantom *lighter* than its background. A fitted surface cannot represent a glyph either
   way.

## Feathering has to be per-edge, and computed geometrically

The first version built the feather by blurring the region mask. That is not equivalent, and it regressed
the text box band from 1.50 to **16.59** levels: the text box has no inset, so its mask is uniformly true,
a blur of a constant returns the constant, and the feather silently vanished. `alpha()` now works from
per-edge distances.

Edges are per-region too. The text box fades **only its bottom** -- the one side meeting a differently
derived signal; its other three sit against the box's own bevel, which the paint should reach. The P/T box
fades all four, because rules run right around it. And its ramp has to be *narrow*: `inset_y=3, feather=2`
puts alpha at 0 within 3 px of the top rule and 1 by 5 px, which is exactly the digits' measured top
clearance -- a wider ramp leaves the digits' tops unpainted and the ghost legible.

Band step after the refactor, rebuilt against the low-res input: 1.50/1.06, 0.63/0.61, 0.47/0.33,
0.57/0.40. Restored.

## Regression found: removing relocal() cost the P/T rule

Rule depth below the box interior:

| source | depth |
|---|---|
| printed high-res | 110.6 |
| template with `relocal` + hold 12 | 107.0 |
| **template without `relocal`** | **34-45** |
| after painting | 19-27 |

`relocal` was dropped because it only tightened the rule's positional scatter from sd 0.92 to 0.79 px while
causing a visible notch where the box sat a couple of px off its own frame. **Scatter was the wrong measure**
-- the rule's *depth* is what a 2-3 px smear destroys, and dropping relocal cost 107 -> 40. Both effects are
real; the fix is not to choose between them.

## The scan beats the merge for this feature

The low-res scan's own P/T rule measures **75-87** against the merge's 34-45. That inverts the working
assumption that structure comes from the bucket at high resolution and only colour from the scan: for a
high-contrast frame feature the merge *smears* what a single scan keeps, because 40 donors' rules do not
land within a pixel of each other.

So the P/T box should probably be sourced from the scan -- upscaled -- rather than from the donor merge,
and the same question is worth asking of every high-contrast rule in the frame. That is the next
experiment, and it is a bigger change than it sounds: it moves the bucket template from "the source of all
structure" to "the source of structure that averaging improves".

## Which images reflect the current code

Regenerated after the region refactor — these are the ones to look at:

| image | what it shows |
|---|---|
| [figures/a30-rebuilt.png](figures/a30-rebuilt.png) | eight 30a cards, low-res input beside rebuilt, whole card |
| [figures/a30-band-check.png](figures/a30-band-check.png) | the lower text box through the P/T box and stamp at 3x, full box width — where the band was |
| [figures/a30-pt-painted.png](figures/a30-pt-painted.png) | P/T box at 6x: input, painted template, rebuilt |

**Superseded, kept only for the reasoning they document** — they predate the destripe removal, the
feathering and the refactor, so their artefacts are not current: `figures/deghost-compare.png`,
`figures/a30-pt-ghost.png`, `figures/ghost-candidates.png`, `figures/ghost-residual-map.png`, `figures/textbox-all-buckets.png`,
`figures/full-cards-6param.png`, `figures/gradient-fill-compare.png`, `lowf-*.png`, `figures/hint-textbox-compare.png`.

## What the band check now shows

No horizontal line at the P/T box height on any of the four cards, and the holo stamp survives intact.
The most prominent remaining defect at this zoom is the **bottom lines**: the rebuilt cards show a garbled
collector number and copyright ("R 0J38", "0/28 R", "10/23 R") where the input reads "R 0064", "R 0182",
"R 0244". That is the donor merge's ghost of forty different collector numbers, never re-rendered — the
item that has been on the open list throughout, now the worst thing in the frame.

# Bottom lines: masked off and repainted

The donor merge cannot supply the collector number, set code, artist or copyright -- forty donors have forty
different ones, so the median is a garbled ghost ("R 0J38" for a card reading "R 0064"). At 3x it was the
most objectionable thing left in the frame.

`bottom_lines.py` masks the strip with the border colour measured off the scan and repaints the text in its
inverse. This is the one region where a **flat fill is exactly right**: the strip is uniform border colour
with no texture to lose.

Layout measured on 48 30a cards, with the stamp and P/T box columns masked out of the detection (both are
light-on-dark and neither is text):

| element | position |
|---|---|
| rarity letter + collector number | row 0, baseline y 986, x 47, e.g. `L 0290` |
| set code + language | row 1, baseline y 1005, x 48, `30A • EN` |
| artist nib, then artist in caps | row 1, after the set code |
| copyright, right-aligned | ink reaches x 697, width 258 px |

Details that came out of measuring rather than assuming:

- **30a prints `L` for basic lands**, not the Scryfall rarity's initial.
- **The copyright's row is determined by the P/T box.** Its ink reaches x=697 at y 974-987, which overlaps
  the P/T box (933-983, x 581-704), so a creature has to drop it to the lower row. That is the whole
  explanation for the 32/16 split across 48 cards, which an earlier version read per card off the scan as
  though it were arbitrary.
- **The artist nib is in mana-font**, already loaded for the mana symbols: `artist-nib` is the chunky angled
  nib 30a prints, against `artist-brush`'s thin pencil.

## Occluders: regions have to know what sits on top of them

The first version erased the lower half of the holo stamp and the bottom of the P/T box. Both were excluded
from the layout *detection* and not from the *fill* -- the same mistake, one layer up, as every other bounds
bug in this document.

`Region.occluders` fixes it compositionally: a region's mask is its own shape minus anything above it, so a
paint step cannot clobber a later element by running first. And the occluders are **conditional on the
card** -- `regions.bottom_strip(has_pt, has_stamp)`. Excluding a region that is not there is equally wrong:
a common has no holo stamp, and masking that area anyway left the template's content standing as a black
notch cut into the frame's bottom edge on Swamp.

[figures/a30-bottom-painted.png](figures/a30-bottom-painted.png) — four cards spanning common/uncommon/rare and
creature/non-creature, input beside rebuilt.

**Still imperfect:** the printed collector line is a condensed gothic and the artist is true small caps;
Beleren is the closest face available, so ours reads a little wider and lighter than the print.

## The holo stamp: painted over, then repainted from a sprite

Three passes tried to *preserve* the merge's stamp and each one clipped it. Painting over it and compositing
a fresh sprite last is both simpler and better, because the stamp is identical on every stamped card:

- **A single high-res scan is 2.27x sharper than the merge** — stamp detail 27.18 against 12.00 on a
  40-donor merged template. Averaging smears it, the same finding as the P/T box's outline rule.
- Drawn **last**, so nothing downstream can clip it. It is no longer an occluder of the bottom strip.

`holo_stamp.py` + `holo_sprite.npy` (28x64) + `holo_alpha.npy`.

### Structure from the sprite, colour from the target

The stamp's *design* is identical everywhere but its *holographic colour* is not: across eight high-res
scans the same stamp reads silvery on `dsk`/`mkc`/`m3c`, cyan on `m19`/`plst`, cream on `mid`
([figures/stamp-candidates.png](figures/stamp-candidates.png)). So the sprite carries structure and the target's own scan
supplies the colour — the same split as the text box and the P/T box. Without it every card would get one
arbitrary cast.

### Position by matching, not thresholding

`_register` finds the offset by correlating the masked sprite against the scan. Brightness thresholding
cannot locate this region at all: the text box directly above the stamp is *brighter* than the stamp, so
every window-based measurement saturated on its own edges and returned the window (sd 0.0 on three sides,
twice). Matching gives a consistent **dy −2, dx 0** across 11 30a rares, sd 0.

### The bounds were wrong twice, the same way

Attempts at y 940 and then y 951 both pulled in rows that are **text box, not stamp** — the sprite carried
8–19 rows of the source card's text box and coloured frame edge, which appeared as a red arc above the oval
and made it look misplaced. Measured per row on both a high-res source and a 30a target, in rows that
exclude the text box, the oval is **x 341–404 (63 wide), bottom at y 985–986**, so **y 959–987**.

I also mis-selected the source card first time by scoring "sharpest stamp window": the winner was a `plst`
card whose different layout puts *artwork* in that window, and gradient energy is maximised by exactly the
wrong content. Candidates have to be filtered to normal-layout cards from expansion/core/masters/commander
sets, and then looked at.

[figures/a30-stamp-sprite.png](figures/a30-stamp-sprite.png) — three stamped 30a cards at 6x, input beside rebuilt.

**Remaining:** the rebuilt oval sits a pixel or two right of the input's and its surrounding dark well is
slightly thinner on the right, both inherited from the template rather than the sprite.

# Three-column comparison: input, ours, and a high-res reference

[figures/a30-three-column.png](figures/a30-three-column.png), one card per colour group.
`vis_compare_3col.py` regenerates it.

| column | what it is |
|---|---|
| 1 | the 30a low-res scan — our actual input |
| 2 | our reconstruction from that scan plus the bucket template |
| 3 | a high-res 2015-frame printing of the same card from another set |

Column 3 is the closest thing to a target that exists: every 30a printing is lowres, so there is no
high-res version of these cards to score against. **Artwork matches on only one of the seven** (Birds of
Paradise) — 30a uses the original Alpha art and modern high-res reprints commissioned new art, so the
overlap is 3 cards in the whole set. Each row is labelled with whether the art and the stamp match. `plst`
(The List) and `sld` (Secret Lair) are excluded as references: both pass a naive set_type filter but have
different bottom-line layouts.

## What it shows

Reading well against the input: `Serra Angel`, `Control Magic`, `Dragon Whelp`, `Birds of Paradise`,
`Sol Ring` — frame, bars, mana costs, P/T boxes, stamp and bottom lines all track, and the flavour text
matches the print word for word.

Two text defects it exposes clearly:

- **`Swamp` renders reminder text the card does not print.** 30a basic lands have an empty text box;
  `oracle_text` carries "({T}: Add {B}.)". The variant selection that would drop it only runs on the hint
  path, and a basic land yields no hint at all (no text to detect), so the computed path renders the full
  oracle text. The computed path's escalation only triggers on box overflow, which one short line never
  causes. The high-res reference confirms the box should be empty.
- **`Paralyze` is set smaller than the print.** Same content, but our line breaking produces more lines, so
  shrink-to-fit drops the size. This is the long-standing "renderer produces too many lines" issue, and it
  is most visible on the text-heaviest cards.

Also still missing on every row: the **set symbol** in the type bar, which the input shows as the 30th
Anniversary mark.

## The text box was painted on the wrong bounds, on three sides

Measured by walking inward from outside the box until the bevel gives way to flat parchment, on 12 high-res
cards: the interior is **y 655-955, x 57-684**. The region in use was `(652, 931, 60, 692)`, wrong on three
sides at once, and each error was visible in the three-column sheet:

| side | was | measured | symptom |
|---|---|---|---|
| right | 692 | 684 | painted **8 px past** the interior, erasing the box's right border (`Serra Angel`) |
| bottom | 931 | 955 | left **24 rows** of the merge's ghost standing (`Swamp`, worst because its box is otherwise empty) |
| left | 60 | 57.5 | 2 px unpainted (`Sol Ring`) |

Fixed, with the P/T box as a conditional occluder so the paint can cover the full interior instead of
stopping short of it.

## Not a defect: the coloured band below the text box

The pink band under `Swamp`'s box looked like an artifact and is not one. It is present unchanged in the raw
donor median, and its sign tracks the bucket's colour -- mean R−B across rows 958-966 is **+101 on the red
buckets, −101 on the blue ones**, +45 on land. Those rows are the text box's own *coloured bottom border*,
which is correct frame structure.

## Real defect: basic lands are in the wrong bucket

`Swamp` sits in `land_none_plain`, whose donors are **non-basic** lands. A basic land's frame geometry
differs -- its box bottom edge sits about 5 px higher -- so the template's coloured border lands where the
card has black border, which is what reads as a band.

Basic lands are **4.0%** of low-res 2015 printings (201 of 5,010) and 5% of 30a's 2015 half, and there are
**1,484** high-res 2015 basic-land donors available, so this is a cheap bucket to add rather than a
modelling problem.

## Still open: the text is set too small on text-heavy cards

`Paralyze` is the extreme case, `Control Magic` and `Dragon Whelp` milder. Same content as the print, but our
line breaking produces more lines, so shrink-to-fit drops the size — the long-standing "renderer produces
too many lines" issue, now the largest remaining fidelity gap. Line *spacing* also reads tight, so
`LEAD_RATIO` is worth re-measuring against the print at the same time.

## Assembly order

The pipeline is now layered, and the order matters because each layer's mask depends on what is above it:

1. bucket template, aligned to the scan
2. artwork from the scan
3. whole-card low-frequency colour transfer
4. text box paint — full interior, P/T box occluding
5. P/T box paint
6. bottom strip fill and its four text fields — P/T box occluding, stamp *not* (it is repainted next)
7. holo stamp sprite, registered by matching, recoloured from the scan
8. name, type line, mana cost, rules text, P/T digits


# Leading and line placement, measured

The "too small / too tightly spaced" text had three separate causes, and only one of them was the
line-count problem I had assumed.

## Not the cause: too many lines

Line counts already matched the print on the cards that looked worst — Paralyze 8/8, Dragon Whelp 6/6,
Serra Angel 4/4. And the hint is usable on **47 of 75** 30a cards with text (63%); when it falls back the
computed size comes out *larger*, not smaller. So shrink-to-fit was not what shrank them.

## Cause 1: splitting a merged run corrupted the pitch

`estimate_pitch` deliberately takes the **smallest** cluster of top-to-top diffs, because paragraph gaps and
the flavour divider only ever enlarge them. But `_split_tall` divides a merged run into equal parts, and
those parts can sit closer together than the true pitch: on `Paralyze` a 53-row merged run became two 26-row
halves, so the smallest diff was 26 against a true pitch of ~31, and `size = pitch/LEAD_RATIO` came out
**24 instead of 28** — the "comically small" text.

Splitting can only ever shrink a diff, never reveal a genuinely smaller pitch, so the pitch is now measured
on the **unsplit** runs (`lines.raw_runs`).

## Cause 2: LEAD_RATIO was very slightly small

Checked at matched sharpness — high-res cards against our own render, since comparing a blurred scan to a
sharp render at one ink threshold is biased. Real pitch 35.00, ink run 30.0 px, which MPlantin needs size
32.9 to produce, so the true ratio is **1.064** against our 1.088: only 0.7 px of size. Left alone; it is
not what anyone was seeing.

## Cause 3: we rendered no paragraph spacing at all

Every line-to-line diff on 36 high-res cards, as a multiple of the estimated pitch:

| | median | n |
|---|---|---|
| within a paragraph | **1.000** | 140 |
| across a paragraph break | **1.542** | 48 |
| flavour divider | 2.069 | — |

So a paragraph break carries **0.54 × pitch** of extra leading, which we did not render — that is the
"spacing not quite enough" on two-paragraph cards. `PARA_GAP = 0.54` now, in `fit_block`'s height
accounting and in the draw loop. The same measurement independently confirms `FLAVOUR_GAP`: the divider gap
comes out 2.069 × pitch against our 1 + 2(0.55) = 2.10.

## The hint now places lines where the scan says they are

Rather than reconstruct spacing from a pitch, the hint path uses each measured line's own position. The
measured positions already encode the paragraph breaks and the divider gap, so nothing has to be inferred.
Line-to-line diffs, print against ours:

| card | print | ours |
|---|---|---|
| `Paralyze` | 42, 75, 30, 41, 31, 32 | **41, 75, 30, 41, 31, 32** |
| `Serra Angel` | 68, 36, 38 | **68, 36, 38** |
| `Birds of Paradise` | 50 | 49 |
| `Dragon Whelp` | 48, 38, 37, 35, 38 | 41, 37, 38, 35, 38 |
| `Control Magic` | 50 | 56 (no hint — 2 lines, see below) |

## Still open

- **Two-line cards get no usable hint.** With only one diff there is no way to tell a line pitch from a
  paragraph gap: `Control Magic`'s single diff is 50, which is a paragraph gap, so the pitch estimate is
  rejected as out of band and the card falls to the computed path. This is most of the 26 "no usable hint"
  cases.
- **More templating-era wording.** `Paralyze` prints "When Paralyze enters the battlefield" where
  `oracle_text` says "When this Aura enters" — so `SELF_REF` needs "Aura" (and the other subtypes), and
  pre-2024 printings need "enters" expanded back to "enters the battlefield". Same class as the card-name
  substitution already handled, another era boundary to measure.

## Paragraph alignment: the mid-sentence gap

Placing lines at their measured positions exposed a second problem immediately: the gaps are now rendered
where the scan says they are, but `break_blocks` still flattened the oracle
(`oracle.replace("\n", " ")`), so the slot after a measured gap received whatever word happened to land
there — "Enchanted creature doesn't" / *gap* / "untap during its controller's untap step."

The gap structure itself says where the paragraphs are: within a paragraph a diff is 1.000 pitch (p90
1.117), across a break 1.542 (p10 1.321), so `PARA_FACTOR = 1.25` sits in the empty band between them.
`para_groups` splits the measured lines there, and when the group count matches the oracle's own paragraph
count each paragraph is broken into exactly its group's slots (`_break_paras`).

`Paralyze`'s 4 paragraphs now map onto `[[0], [1,2], [3,4], [5,6,7]]`, and **`Dragon Whelp`'s line breaks
are identical to the print's**, line for line.

## Two more templating eras

Both decided by date, for the same reason as the card-name substitution — both readings fit any measured
layout, so fitting cannot choose:

- **`SELF_REF` was missing the subtypes.** Oracle says "this Aura", "this Equipment", "this Vehicle" as
  readily as "this creature". `Paralyze` prints its own name; without "Aura" in the pattern the substitution
  never fired.
- **"enters" was shortened from "enters the battlefield"** with Bloomburrow, **2024-08-02**. Every earlier
  printing spells it out. `ENTERS_ERA` handles it, and it affects **972 of 5,689** low-res 2015 printings.

`Paralyze` now reconstructs as "When Paralyze enters the battlefield, tap enchanted creature."

## Still open, now quantified

**Our text is systematically narrower than the print.** Summed per-line ink width, ours over the print's:
`Dragon Whelp` 0.898, `Paralyze` 0.825. `break_exact` cannot stretch text — it only chooses break points —
so when the total is short every line falls short of its measured target and the card wraps early. Since
the wording now matches on `Dragon Whelp`, the residual 10% is **size**: the hint's
`size = pitch / LEAD_RATIO` is still too small. Calibrating size by matching *width* against a known string
is the right measurement and is not done yet; the earlier attempt via ink height gave 1.064, which is a
weaker constraint because it depends on the font's ascender-to-descender ratio matching the print's.

**`line_extents` mismeasures short lines on blurred scans.** `Serra Angel`'s first line is "Flying,
vigilance", about 234 px, but measures **607** on the low-res input — its threshold (18 levels below the
row's 95th percentile) catches box texture across the full width when the row holds little ink. That feeds
the DP a bogus target. Total ratio for that card reads 0.721 as a result, which is a measurement artefact
rather than a rendering one.

# Size and width from the scan

The text was systematically ~10-17% narrower than the print, which is what made lines wrap early.
`break_exact` cannot stretch text -- it only chooses break points -- so a short total leaves every line
short of its measured target. Three fixes, each measured.

## The size search works now that paragraphs are constrained

Fitting the size to the measured widths was tried earlier and rejected as **degenerate**: the breaker could
re-break freely, so a smaller size just packed more words per line and reported the same error. Nothing
pinned the scale.

Paragraph-aware breaking changes that. Each paragraph must occupy exactly the number of lines the scan
measured for it, so a size that is too small leaves every line short of its target and one that is too large
overflows. The optimum is identifiable, and `SIZE_SEARCH = 8` now finds it instead of trusting
`pitch / LEAD_RATIO`.

## line_extents was thresholding per row

A per-row threshold fails on a row holding little ink: with no glyphs to set the scale, the row's own 95th
percentile sits in the box texture and an 18-level cut catches that texture across the whole box.
`Serra Angel`'s "Flying, vigilance" is about 234 px and measured **607** -- a full-width bogus target handed
straight to the breaker. Calibrating the cut on the whole box gives every row the same glyph-derived scale;
that line now measures 258.

## Merged runs must be split at the pitch, not in half

Equal halves do not line up with the real lines. A 53-row merge of two lines at pitch 31 is line one at
`a..a+28` and line two at `a+31..a+53`, so halving it put both halves across the boundary and every measured
extent came out wrong: `Paralyze`'s second line measured **534 px** where the card's is ~230, and the breaker
duly broke the sentence in the wrong place. `_split_tall` now places parts a pitch apart. That line now
measures 259.

## Result

Summed per-line ink width, ours over the print's:

| card | before | after |
|---|---|---|
| `Paralyze` | 0.825 | **0.987** |
| `Dragon Whelp` | 0.898 | **0.982** |
| `Serra Angel` | 0.721 | **0.989** |
| `Howling Mine` | — | **0.982** |
| `White Knight` | — | 0.925 |
| median | | **0.982** |

`Dragon Whelp`'s line breaks are now identical to the print's, line for line; `Paralyze` matches on three of
its four paragraphs and differs by one break position in the second.

Cards with **no usable hint** are untouched by all of this and remain the weak spot: `Birds of Paradise`
0.900 and `Sol Ring` 0.844, both because one or two detected lines cannot distinguish a line pitch from a
paragraph gap.

## Horizontal alignment: resolved

This document carried "real cards mix left-justified and centred rules text and we could not establish the
rule" as unresolved for a long time, with left-justified adopted by decision. `Sol Ring` is the counter-
example: 30a centres it both ways, which is why ours differed.

Measured per line across 30a, grouped by the card's total detected line count:

| lines on card | centred | left |
|---|---|---|
| 1 | **16** | 5 |
| 2 | 2 | **24** |
| 3 | 0 | **45** |
| 4 | 0 | **44** |
| 5 | 0 | **55** |
| 6 | 0 | **96** |

So the rule is simply that a **single-line block is centred** and everything else is left-justified. An
earlier reading of the hold-out set suggested 3-line cards were centred too; that was three samples of one
card.

**But the rule is only needed when there is no scan.** `line_extents` already measures each line's left
edge, and the hint now carries it (`lefts`), so horizontal placement is read rather than inferred: a line
whose measured left sits at the box edge is drawn left-justified, one that starts well inside is centred on
its measured centre, so a small width difference cannot shift it sideways. The rule (`CENTRE_MAX_LINES = 1`)
applies only on the computed path.

Per-line left / centre, print against ours:

| card | print | ours |
|---|---|---|
| `Sol Ring` | 275 / 374 | 292 / **377** |
| `Swamp` | 265 / 371 | 291 / **376** |
| `Paralyze` | all at left 72 | all at left 72, centres within 5 px |
| `Dragon Whelp` | all at left 72 | all at left 72, centres within 6 px |

## Correction: Swamp's text box is not empty

An earlier section claimed 30a basic lands print no rules text and that we were rendering reminder text the
card does not have. Wrong: `Swamp` prints "({T}: Add {B}.)" and the measurement shows it plainly -- ink from
x 265 to 478 at y 697. It is **centred**, which is why it looked absent next to our left-justified version.
The defect was alignment, not spurious text.

## The paragraph count is known, so the pitch is not needed

The hint used to require a line pitch, estimated from the gaps between detected lines, and 37% of 30a cards
were rejected for want of one. That requirement was unnecessary. Three facts make it so:

1. **The paragraph count is the oracle text's newline count.** So the k-1 largest gaps within the oracle's
   lines *are* the paragraph breaks -- no pitch threshold is needed to classify them (`PARA_FACTOR` is now
   only a fallback for when the count is unknown).
2. **The oracle/flavour divider is known too**, at the index `split_at_divider` already computes.
3. **Baselines come from the measured line tops** and horizontal placement from the measured left edges, so
   the pitch was never actually used to *place* anything -- only to guess a size, which width matching does
   better.

Excluding the divider from the pitch is what recovered the "no hint" cards. On a card with one oracle line
and two flavour lines, *every* gap is a break; averaging them gave a pitch over 40, a derived size outside
the plausible band, and the hint was thrown away. That was Lightning Bolt, Black Knight, Karma, Samite
Healer and the Plains printings -- all with clean line detection.

Cards whose every paragraph is a single line have no line-pitch gap at all, so the pitch is legitimately
`None`; the size search then runs the whole plausible band and is scored purely on ink-width agreement.
Control Magic was the clearest case: its one gap of 50 px is a paragraph break, reading it as a pitch gave
size 46, out of band, hint discarded.

Hint coverage over all 297 30a cards with text:

| | coverage |
|---|---|
| pitch required | 63% |
| paragraph count known | 90% |

Width ratio, ours over the print, on the review set: Control Magic 0.990, Paralyze 0.987, Dragon Whelp 0.982,
Birds of Paradise 0.981, Sol Ring 0.960.

Residuals, both understood:

- **`SIZE_OK`'s ceiling is now 42, not 38.** The 38 was calibrated on multi-line oracle text, which is the
  wrong evidence for a one-line block: a single centred reminder line sets larger than any wrapped paragraph.
  Tested on output rather than on hint counts, 3 cards improve and none regress -- Pearled Unicorn
  0.871 -> 1.029, Lightning Bolt 0.887 -> 0.980, Rod of Ruin 0.895 -> 0.973, Swamp 0.901 -> 0.948. An earlier
  version of this note rejected the change as "+3 of 297, within noise". That was bad reasoning: it counted
  cards moving between the no-hint and no-break LABELS, which says nothing about the rendered image. Frozen
  Shade, the "cost" of the change, renders identically either way (ratio 1.052, 6 lines).
- **14 cards detect lines but cannot be broken to them.** These are the merged-run cases `_split_tall`
  handles imperfectly (Frozen Shade, Granite Gargoyle: note the 55 px and 75 px "lines" in their width
  lists, which are fragments, not lines).

### The break cost is a diagnostic for "our text is not what was printed"

`break_exact` returns a width-matching cost, and the renderer already uses it to pick among `text_variants`.
Over the 268 30a cards that get a usable hint, selecting as the renderer does, that cost is:

| quantile | cost |
|---|---|
| 50th | 32 |
| 75th | 111 |
| 90th | 1135 |
| 99th | 6387 |

Variant 0 (the full modern oracle text) wins 235 times, variant 1 (reminder-stripped / keyword-joined) 31,
variant 2 twice.

A cost in the thousands means **no** variant we generate explains the measured ink, i.e. 30a printed wording
we are not reconstructing: `Hypnotic Specter` 10666, `Time Vault` 10413, `Drudge Skeletons` 7487,
`White Knight` 5846. `White Knight` is the case already named in `render_card.py` -- the card prints the
compact "First strike, protection from black" -- so a high cost is a *usable signal for which cards need
another variant*, not noise. Worth mining before adding variants by guesswork.

`Black Knight` is the same family seen from the other side: it prints the keyword lines without their
reminder text, its detected pitch of 52.5 implies size 48 (outside the band), so it gets no hint, and the
computed path renders both full reminders -- 7 lines against the print's 5, the worst width ratio in the
review set at 1.391. The computed path has no measurement to select a variant against, so this is the cost of
falling back rather than a separate defect.

## Reminder text: measure it where you can, and use the prior only where you cannot

Printings vary in whether they carry a keyword's reminder text, and the variation is systematic. From the
190 cards where Scryfall has a real `printed_text` and the oracle has a parenthetical, fraction that STRIP:

| set_type | strips | | rarity within `expansion` | strips |
|---|---|---|---|---|
| `promo` | 24/24 (100%) | | mythic | 15/16 (94%) |
| `masterpiece` | 68/70 (97%) | | rare | 2/9 (22%) |
| `expansion` | 19/41 (46%) | | uncommon | 2/10 (20%) |
| `box` | 19/48 (40%) | | common | 0/6 (0%) |

Two separable axes: premium product types strip almost always, and within an ordinary set the effect is
rarity-graded but only really bites at **mythic** -- rare behaves like uncommon (22% vs 20%), not like mythic.

**The prior is deliberately not used when a scan exists**, because measured fit is strictly better than a
population rule. On 30a, of 57 cards where a keyword reminder could be stripped, the fit prefers stripping on
33 and the cost margin is not subtle -- Wall of Brambles 59289 -> 31, Giant Spider 49227 -> 977, The Hive
7961 -> 147. More to the point, a blanket rule is *wrong* on the rest: `Forest` and `Tropical Island` have
their mana-ability reminder stripped by the `REMINDER` regex, and it is genuinely printed, so stripping
overflows; `Timetwister`, `Sleight of Mind` and `Magical Hack` cost 508-2830 full against 25000+ stripped.
Three cards would be clearly damaged. (`REMINDER` being over-broad enough to eat a land's mana reminder is a
real defect, just one the fit currently masks.)

So `strips_reminder()` applies on the **computed path only**, where there is nothing to fit against.
`Black Knight` is the case that motivated it: its detected pitch of 52.5 implies size 48, outside the
plausible band even at 42, so it gets no hint, and the computed path was rendering both keywords' full
reminder text -- 7 lines against the print's 5, width ratio 1.391, the worst in the review set. With the
prior: **5 lines, ratio 0.893**.

Computed-path cards after the change (11 on 30a): 4 within 1.5% of the print's ink
(`Veteran Bodyguard` 1.015, `Samite Healer` 1.005, `Mesa Pegasus` 1.003, `Black Knight` 0.893), the rest are
the basic- and dual-land bucket that is not supported yet. `Scrubland`'s "ratio 247" is a division artifact,
not an error: the line detector finds 0 lines in its box, so the denominator is clamped to 1.

## A scoreable test set: low-res in, real high-res of the same card as ground truth

Until now nothing here could be scored. No 30a printing has a high-res scan -- that is the whole problem --
so the 30a sheet is judged by eye, and its third column falls back to a different-artwork printing when it
must (`Swamp` showed `art=diff`).

There are real test cases. Requiring the same `illustration_id`, the same bucket (frame, border, effects,
stamp status, P/T box) and a different set, with one side `lowres`/`placeholder` and the other
`highres_scan`, gives **474 pairs** covering all eight colour buckets. `vis_holdout_3col.py` builds the
sheet; `holdout_pairs.json` is the set.

Two filters matter, and both were found by getting them wrong first:

- **The low-res side must actually be lower-res.** `image_status` is not reliable: only **24 of 113** sampled
  pairs have less high-frequency energy in the art window than their reference (ratio < 0.75). For the rest
  there is nothing to reconstruct, and including them makes naive upscaling look free.
- **`frame_effects` must be empty.** Our templates are keyed on colour/box/stamp only, so a `legendary`
  frame gets rebuilt with a plain one. `Tazri, Stalwart Survivor` was in the first run purely as a bucket
  mismatch. This is a real gap in `template_for()`, not just an eval artifact.

### The first version of this evaluation was invalid

`align_to(target, img)` shifts **img** onto **target** and returns img, so the reference must be the second
argument. I passed `align_to(ref, low)`, which returned the **low-res scan**. Every number reported "vs
reference" was really low-vs-shifted-low, and the sheet's third column was column one again.

Two tells were visible and I talked past both:

- the set symbol was identical between the leftmost and rightmost column -- caught by inspection, not by me;
- "ref lines" agreed exactly with "low lines" on 5 of 6 cards, because they *were* low's lines.

It also produced three confident-but-empty conclusions: that the rebuild was 8.34 dB behind the low-res,
that a blur sweep failed to close the gap, and that DC correction gained 0.02 dB. All three were measuring
an image against a shifted copy of itself. The corrected numbers are below.

### The pairs are genuinely low-res

Worth confirming, since the reversed alignment made them look fake. Resampling the true reference to each CDN
width and matching against the low-res side gives the native resolution actually behind each "low-res" image:

| card | native |
|---|---|
| Thunderbreak Regent, Hornet Nest, Command Beacon | **146 px** |
| Selfless Spirit, Wall of Limbs | 204 px |
| Crashing Drawbridge | 280 px |
| *30a Birds of Paradise, for scale* | *146 px* |

So these are 2.7x-5x upscales, the same regime as 30a. And the reference's detail measure is 16-28 against
the low-res side's 3-9, which is what a real high-res scan should look like.

### What it says

Corrected, against the real reference:

| region | low-res | rebuilt | delta |
|---|---|---|---|
| title | 15.37 | 11.94 | -3.43 |
| type_bar | 14.67 | 13.27 | -1.41 |
| textbox | 11.71 | 11.20 | **-0.51** |

So in the text box the rebuild is level with the low-res input, not 8 dB behind. It is behind on the title and
type bar, where the text is large and a small size error shows up as a big pixel error.

Layout against the real reference is weaker than the invalid version claimed: line count matches on **4/6**
and mean width error is **19.6%** (was "5/6 and 4.1%", both measured against the low-res). Part of this is a
flaw in the pair selection rather than in the renderer -- pairs are not required to share printed text, so
`Hornet Nest` has 7 reference lines against our 5 because the m15 printing carries reminder text the tdc one
does not. Requiring equal `oracle_text` (as the print-to-print floor test already does) is the fix.

The print-to-print floor figures earlier in this document are invalid for the same reason and are not
reproduced here.

## Defects the real reference exposes

`figures/stamp_check2.png` -- low-res | ours | true high-res, at 3x -- shows three things at once:

1. **The holo stamp is composited too small and shifted up-left.** It is drawn (the layering order is right:
   `HS.paint` runs after the box fills), but the sprite was lifted from a 30a scan and registered on 30a, and
   it does not match the modern stamp's size or position. The reference's oval is visibly larger and sits
   lower. The stamp design also differs by era -- the 2025 `tdc` printing and the older `m15`/`pemn` ones are
   not the same artwork -- so one sprite cannot serve every printing.
2. **Rules text is drawn too low, into the stamp band.** `Thunderbreak Regent` renders "lake." at y~940-960
   where both the low-res input and the reference have plain frame. The last flavour line is placed roughly a
   line lower than the print's.
3. **The text box fill flattens the frame curve above the stamp.** In our output the bevel above the stamp is
   a smooth white region; in both the input and the reference it is a curved moulding. The fill's bottom edge
   is covering structure it should leave alone.


## Layout of this directory

Top level is the live pipeline and the data it reads:

- `rebuild_a30.py` -- the assembly. `render_card.py`, `layout_hint.py`, `lines.py` -- text. `regions.py`,
  `gradient_fill.py`, `build_templates.py` -- frame surfaces. `holo_stamp.py`, `bottom_lines.py`,
  `set_symbol.py` -- the elements the donor merge cannot supply. `watermark.py`, `rebuild2.py`, `holdout.py`,
  `holdout_set.py`, `mana.py`, `frame_template.py`, `fetch_bucket.py` -- support.
- `vis_compare_3col.py` builds `figures/a30-three-column.png`; `vis_holdout_3col.py` builds
  `figures/holdout-three-column.png`. Those two sheets are the review artefacts.
- `calib_*.json`, `real_line_geom.json` are read at render time. `holdout_pairs.json` is the evaluation set.
  `sym30a_*.npy`, `holo_sprite.npy`, `holo_alpha.npy` are cached sprites.

`figures/` holds every image this document references. `archive/` holds one-off measurement and visualisation
scripts that are not part of the pipeline but produced constants and figures cited here -- `archive/tint_profile.py`
for `TINT_X0`/`TINT_W`, `archive/border_probe.py` for the border-probe work, `archive/perceptual.py` and `archive/ghost_metric.py` for
metrics that were tried and reported, and the `vis_*` and `eval_*` scripts behind individual figures. They are
kept because deleting them would leave measurements in this document unreproducible; they are not expected to
run from `archive/` without putting the parent directory on the path.

## The fourth column: signed, sharpness-matched difference

`figures/a30-three-column.png` carries a fourth panel, from `diff_panel.py`: our reconstruction minus the
low-res input. Two decisions make it read as *error* rather than as noise.

**Signed, not absolute.** Red = ours brighter, blue = ours darker, neutral = agreement. The direction is half
the diagnosis: the background lift that put a light patch beside 30a's wordmark shows as an unmistakable red
blob, where `|difference|` would only say "disagreement here". Fixed scale of +-40 levels so rows compare.

**Blurred to the scan's own detail level first** (`match_sigma`, typically 1.0-1.25 px here). Without it the map
is dominated by the fact that our text is rendered from fonts and the input is a 2.7-5x upscale, so every glyph
edge differs even when the layout is perfect.

Read it knowing that the border, bottom credit line, text box interior and set symbol are all *deliberately*
replaced, so they light up and should be read as "changed", not "wrong". The art region correctly reads as
agreement, since it is copied from the input.

### What it immediately showed

Two systematic patterns, neither of which earlier region PSNR had separated:

- **Every frame box outlined in blue** -- title, art, type bar, text box, card edge. Our frame rules sit darker
  than the scan's.
- **Every glyph outlined in red.** The obvious reading is "our text is too light", and that is wrong. Measured
  in the text box, blur-matched: ink darkness is ours 92.0 against the scan's 98.3 on `Serra Angel` and 89.0
  against 87.0 on `Paralyze`, with contrast 146 vs 148 -- equal within noise. What differs is **ink area, at
  0.805 to 0.917 of the scan's** across four cards. The glyphs are *thinner*, not lighter, so their margins
  read as brighter. That points at stroke weight, not ink colour -- and it is consistent with the width ratio
  sitting a shade under 1.0.

## Holo stamp: stacked matte instead of one lifted scan

The single-scan sprite was sharp but wrong in extent. Stacking 40 high-res stamped donors and solving an alpha
matte the same way `set_symbol` does puts the real stamp at **55x80 px against the old region's 28x64** -- which
is exactly why it composited undersized and offset up-left. The matte also covers the oval *and* its dark
surround as one unit, so the black margin travels with the stamp rather than being left to whatever painted the
bottom of the text box.

Extraction is reliable for only one era so far, stacking by release date:

| era | coverage | matte |
|---|---|---|
| 2015-2019 | 0.359 | fragmentary |
| **2020-2022** | **0.454** | **clean and complete** |
| 2023-2025 | 0.146 | mostly empty |

Matte IoU is 0.680 between the first two bins and 0.31-0.37 against the third, so the stamp design does change
over time -- but the two poor bins are extraction failures, not established differences: the regression needs
background variation and those pools give it less. Cards outside the good bin keep the single-scan path rather
than being handed a sprite known to be broken. 30a released 2022-11-28, so the good bin is the era-correct one
for the actual deliverable.

`figures/stamp_sprites.png` shows all three bins; `figures/stamp_matte_check.png` shows the result on 30a.

**Residual, honestly:** two artifacts survive, both from the same cause -- the matte window is wider than the
stamp needs, so it admits averaged donor bottom-line text at its edges. A ghost "ISON" was removed by
median-filtering the dark surround, but a stray "T" remains at the right edge and a faint rectangular seam is
visible in the surround on some cards. Note the surround's texture sd went 20.12 -> 22.13 across that filter,
i.e. *up*: the ghost visibly went but the metric got worse, so the filter is not the right fix. Restricting the
matte to the oval plus a fixed margin, rather than a rectangular window, is.

## Vertical registration: the ink-top landmark was wrong

Item 4 first, because it closed with no work. The difference panel outlines every frame box in blue, which
looks like "our rules are too dark". Integrated absorption under a rule profile is conserved under blur while
the profile minimum is not, so the two separate sharpness from ink: across five rules and five cards,
**absorption ours/scan is 0.999** and the **minimum is 1.030**. Same total ink, 3% deeper trough -- our rules
are marginally sharper, not darker. Not a defect.

Item 1 turned out to be a much larger bug than the sub-pixel quantisation it was aimed at. Measuring the
vertical shift that best registers our text box against the scan gave a consistent **median -2.0 px**: all our
text sat two pixels low. Cause: `ASC_EM` was 0.774, MPlantin's **ascender**, but a line's ink top is normally a
**capital**. At size 100 MPlantin's ascent is 78 while 'H' starts 9 units lower, so cap-to-baseline is 0.690 em.

Calibrated from the measured shift as `ASC_EM + dy/size`: 0.745, 0.720, 0.716, 0.720, 0.720, 0.721 -> median
**0.720**, which correctly lands between cap height (0.690) and ascender (0.774), since most lines begin with a
capital and some also carry a true ascender.

| | before | after |
|---|---|---|
| best vertical shift, median | -2.0 px | **0.0 px** |
| mean abs shift, excluding `Swamp` | 1.82 px | **0.20 px** |
| mean text-box rms, same 5 cards | 29.52 | **27.86** |

`subpixel_tops` was added in the same pass: run tops are the first row reaching `MIN_PIX`, quantising every
baseline to a whole row. Interpolating the crossing gives a fractional top. Honestly, it is mostly a *constant*
-- the correction is -0.799 px with sd only 0.146 -- because the row before the detected top typically already
carries ~3 dark pixels against `MIN_PIX = 4`. `ASC_EM` was calibrated with it active, so the two are jointly
fitted and should not be changed independently.

**Remaining:** `Swamp` still wants +5.8 px and did not move, and `Serra Angel` is now +1.0 px overcorrected
(its implied ratio was 0.745, the high end). Swamp is the single-centred-line case that has been an outlier in
every text measurement here -- ink-area ratio, implied `ASC_EM`, and now this -- which points at the computed
centring path rather than at `ASC_EM`.

## Regenerating the review sheets

`make_sheets.py` builds both, and reports which were stale first:

    python make_sheets.py            # regenerate both
    python make_sheets.py --check    # report staleness only; exit 1 if anything is stale

The two sheets come from separate scripts but read the same renderer modules, so a change to `render_card`,
`lines`, `layout_hint`, `regions`, `gradient_fill`, `holo_stamp`, `set_symbol`, `bottom_lines`, `watermark`,
`diff_panel`, `rebuild_a30` or `build_templates` invalidates **both**. Running them by hand twice left
`holdout-three-column.png` behind the 30a sheet by a stamp fix and a 2 px baseline fix. The dependency list is
explicit rather than a glob, because a glob would drag in the eval and build scripts, which do not change what
a sheet looks like.

Both sheets need `default-cards.json` and a warm image cache, so they run where that data lives, not from a
bare checkout of this directory.

## Italic reminder text

Reminder text is italic on real cards, parentheses included. `split_reminder` divides a text run into
upright and italic pieces by parenthesis depth, and the depth is **threaded across lines** so a reminder that
wraps -- "(This creature can't be blocked" / "except by creatures with flying.)" -- stays italic on the
continuation, which has no opening bracket of its own. Mana symbols inside a reminder stay upright, as printed.

Shearing costs nothing in layout: glyphs are transformed after rasterisation and the pen still advances by
`getlength`, so line breaking and every measured position are untouched and no constant needed recalibrating.

Only 4 of the 30a cards render a parenthetical at all -- `Swamp`, `Island`, `Volcanic Island`, `Magical Hack` --
because the fit strips reminder text on the rest, which is correct for that printing. The feature matters much
more on the 25.4% of the wider low-res corpus that keeps it. See `figures/italic_check.png`.

### It exposed a larger defect on basic lands

The same crop shows the low-res `Swamp` text box dominated by a large faded mana symbol -- the basic land's
watermark -- and our render has none of it. Measured as the interior's p5-p95 spread:

| card | input | ours |
|---|---|---|
| `Swamp` | see figures | flat by comparison |

We synthesise the text box interior (`gradient_fill`), which is what removes the ghost and the striping, and it
necessarily erases the watermark too. That is invisible on ordinary cards but on a basic land the watermark IS
the text box. It compounds the per-colour land template work rather than duplicating it: the template supplies
the frame tint, the watermark is per-card content that has to be preserved or resynthesised.
