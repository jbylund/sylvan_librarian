# Smart upscaling of low-res scans — 30A Black Lotus

> Archived experiment for [#795](https://github.com/jbylund/sylvan_librarian/issues/795), not meant to merge. Only code, notes and JSON are here: images, `.npy` sprites, fonts and the HTML report are left out, so links to them are broken. The scripts do not run as they stand: they expect those files, the Beleren font, the `mana-font` package and a temporary directory (written as `SCRATCHPAD`).

Working artifacts for [#795](https://github.com/jbylund/sylvan_librarian/issues/795). Open
[lotus_recon.html](./figures/lotus_recon.html) in a browser — self-contained, no server needed.

The 30A scan is 745×1040 like every Scryfall PNG but holds real detail only to ~485 px of width
(~0.65 Nyquist), measured by roundtrip RMSE and radial power spectrum.

## Approach: build a blank, then put the card back on it

Merge enough high-res cards matched on type, border, frame generation and foil stamp, and the median
gives a genuine **blank**. Anything identical across the pool survives; anything that varies averages
back to background.

Donor pool: 521 high-res English paper cards have `type_line == "Artifact"` with the 2015 frame, black
border, normal layout, no frame effects, rare/mythic (so they carry the holo stamp). 150 sampled across
89 sets, capped at 2 per set; the **82 most geometrically consistent** with 30A kept (7-landmark spread
≤ 2.43 px). Median-merged → [template-blank-used.png](./figures/template-blank-used.png).

| survives the merge | averages away |
|---|---|
| frame, bevels, borders (identical) | title, mana cost, set symbol |
| type line **"Artifact"** (pool is exactly that type) | oracle text, artwork, artist credit |
| holo stamp, copyright line (year aside) | |

Only the title bar needed cleaning — most cards start the name at the same x and put one mana symbol
in the same place, so a ghost survives. Inpainted with a per-column ramp plus a normalised-convolution
residual fill.

Then reassembled on top:

| element | source |
|---|---|
| artwork | `o90p #2` (oversized 1990s promo, illustration `54436824`) at scale 1.100, offset (142, 95) |
| name, oracle text | re-rendered in Beleren Bold / MPlantin, sizes solved against measured ink width |
| `{0}` mana cost | median of the 22 high-res Artifact cards that also cost `{0}` |
| 30TH EDITION wordmark, tap symbol, bottom lines | kept from the 30A scan — no donor exists, or not yet re-rendered |

| build | bevel edge contrast | flat-region noise |
|---|---|---|
| 30a as-served | 50.23 | 1.48 |
| patched build (superseded) | 106.95 | 1.02 |
| **blank template** | **133.90** | 2.12 |

## Why the earlier patched build looked bad

It repaired the original scan region by region — upscaled frame, grafted donor high-band, re-rendered
text — and accumulated defects that starting from a blank removes at once: fuzzy bar edges, vertical
shadows in the text box, a soft holo stamp.

Its worst single bug was the **art window**. I had guessed (117, 568, 40, 705); read off the frame's own
inner rules it is **(118, 575, 58, 685)** — 18 px too wide on the left, 20 px on the right, and the
wrong aspect ratio. That pasted artwork over the side bevels and stretched it. With the correct window
the placement verifies to ±0.2 px across a 3×3 tile grid, and the residual difference is uniform across
the window (centre 16.55, edges 14–19), i.e. tone rather than geometry.

## Art source: why the oversized promo beat the Alpha/Beta scans

| art source | detail 0.3–0.6N | noise 0.8–1.0N | separation |
|---|---|---|---|
| 30a, as served | −4.18 | −6.83 | +2.66 |
| **o90p #2** | **−3.37** | **−5.18** | **+1.81** |
| mean of 4× 1993 scans | −3.27 | −3.04 | −0.23 |

The 1993 scans carry more energy above 0.8 Nyquist but it is the printed card's halftone screen, not
detail. Averaging does not suppress it — the screen is in the object, so it is identical in every scan.
Descreening works (four discrete Fourier peaks at (±0.649, ±0.648), magnitude 689,356 vs 28,415 for
o90p; notch ~48 peaks per channel) and lifts their separation from −0.36 to +0.75, but what remains is
broadband grain and o90p still wins. See [cmp-art-source-candidates.png](./figures/cmp-art-source-candidates.png).

## The mid-band trap

Transferring a donor only *above* the scan's 485 px cutoff barely helps: the 30A transfer function is
already down to **0.43 at 0.65 Nyquist**, so the mid-band is attenuated, not intact.

| art variant | low 0.15–0.35N | mid 0.35–0.65N | high 0.65–1.0N |
|---|---|---|---|
| 30a as-served | −2.68 | −4.56 | −6.75 |
| high band only | −2.70 | −4.36 | −4.64 |
| **colour below 40 px, rest from donor** | **−2.38** | **−3.27** | **−4.41** |

Take everything structural from the donor; keep only enough low-frequency content to carry colour.

## Routes that don't work

| attempt | result |
|---|---|
| invariance-masked cross-set graft | 10.5% of card, all smooth background; +0.44 dB same-era, −0.16 dB distant-era |
| global affine fit per donor | impossible — implied shift varies 2–9 px *between bevels of one card* |
| Wiener deconvolution, measured MTF | −0.85 dB; every λ worse than doing nothing |
| 88th-percentile merge to erase ghosts harder | brightens each zone into a visible block, washes out the holo stamp — see `figures/template-blank-percentile88-rejected.png` |

Deconvolution cannot help because the degradation **aliases**: information above 485 px is destroyed,
not attenuated, so inverting the transfer function only amplifies survivors into ringing.

An invariance mask is the wrong tool for a frame: it rejects the bevel precisely *because* donors
disagree there. Merging is right; masking is not.

## Still unfixed

- Collector line, set code, artist credit, copyright are still the blurred original. Same re-render
  treatment next, plus the repo's mana font for the tap symbol.
- Flat-region noise up slightly (1.02 → 2.12); 82 donors is a modest stack, more would reduce it.
- Transplanted artwork carries the donor print's colour and contrast, reading more saturated than 30A.

## Files

| file | what |
|---|---|
| `figures/30a-228-as-served.png` / `figures/30a-228-rebuilt.png` | input and output, full 745×1040 |
| `figures/template-blank-used.png` | the blank template in the current build |
| `figures/template-blank-median.png` | raw median before the title-bar inpaint |
| `figures/template-blank-percentile88-rejected.png` | the percentile variant, for comparison |
| `figures/cmp-full-cards.png` | before/after |
| `figures/cmp-three-builds.png` | as-served / patched / blank-template |
| `figures/cmp-art.png`, `figures/cmp-bevel-4x.png`, `figures/cmp-title-3x.png`, `figures/cmp-typeline-3x.png`, `figures/cmp-oracle-3x.png`, `figures/cmp-bottom-3x.png` | region zooms |
| `figures/cmp-art-source-candidates.png` | o90p vs descreened 1993 combinations |
| `archive/get_blank_donors.py`, `archive/frame_template.py`, `archive/rebuild.py`, `archive/rebuild2.py` | donor fetch, registration helpers, current pipeline |
| `archive/fit_affine.py`, `archive/graft_piecewise.py` | superseded donor-graft attempts, kept as negative results |

## Gotchas

- **Donor filtering.** `frame=2015 AND border=black AND layout=normal` admits `cmb1`/`cmb2`/`mb2`
  (Mystery Booster *playtest* cards) and `ovnt` (oversized). Needs a `set_type` allowlist.
- **Read geometry off the frame, don't guess it.** The art window error above was the single largest
  visual defect in the whole exercise.
- **Register to the sharpest available reference.** Donor-to-blurry-target caps at ~3 px;
  sharp-to-sharp reaches 0.036 px. Bound the search to ±8 px and anchor on a content-free frame strip —
  naive phase correlation mis-locked two of sixteen cards by ~17 px.
- **Sharpness metrics that reward noise.** Laplacian variance ranked a speckled 2014 scan above a clean
  merge, and dithered 1993 scans above a clean promo. Measure edge contrast and flat-region noise
  separately.
- **Lowpass by blurring, not resizing.** A colour/structure split done as "resize to 40 px wide and
  back" is an 18× Lanczos upscale — harmless on artwork, rings badly at frame edges.
- **`np.median` returns float64.** `Image.fromarray(a, mode="F")` needs float32 and silently
  reinterprets float64 memory as garbage, surfacing later as NaN from a cumsum.
- **Shift sub-pixel by resampling, not FFT,** for images with strong borders — a Fourier shift assumes
  periodicity and rings at the card edge.
- **Inpainting under text.** Grey-scale closing eats frame rules and bevels along with glyphs; confining
  the mask to glyph rows leaves halo stubs outside the band; closing a solid word-shaped blob leaves a
  bright rectangle. What works: per-column ramp between ink-free rows, normalised-convolution residual
  fill, replace only pixels the old text darkened.
- **Fit text on ink width, not height.** Height-based fits under-estimate by ~35% because thresholding
  clips thin stroke tops. Sanity-check against a sharp card of known text.
- **Measure left edges from a window clear of the bevel,** or the bevel counts as ink and the fitted
  left edge lands ~5 px too far left.
- **PIL:** `GaussianBlur` rejects float ("F") mode; the Beleren npm tarball extracts its directory as
  mode 644 with no execute bit.

## Not reproducible end-to-end yet

`archive/rebuild2.py` holds the current pipeline but is driven from ad-hoc scratch state (Scryfall bulk data
`default-cards` 2026-07-28, downloaded donor images, solved fit constants). Consolidating into a single
entry point that takes a Scryfall id is unstarted.


## Directory map

This file covers the first pass: proving a median-merged blank works, on one card. Everything after it
lives in subdirectories, none of which this document previously linked.

- **[renderer/](./renderer/)** -- the generic renderer, and where the work now happens. Rebuilds any 2015-frame
  card from its low-res scan plus its bucket template: text layout read off the scan, text box and P/T box
  synthesised, bottom credit line and holo stamp repainted, set symbol reconstructed per (set, rarity). Has its
  own README with the provenance of every constant.
- **[templates/](./templates/)** -- the merged blank templates, one per bucket, plus a contact sheet.
- **[bucket-2015-artifact/](./bucket-2015-artifact/)** -- the first bucket explored end to end. Holds
  [bounds-2015.json](./bucket-2015-artifact/bounds-2015.json), the measured frame-element bounds that `renderer/` still reads.

`figures/` holds the images this document references; `archive/` holds the early-stage scripts it cites.
