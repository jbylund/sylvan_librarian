"""Locate a card's border-to-frame transition by probing inward from each edge.

Sub-pixel-stable on all four sides, and derived from the image rather than from a hand-typed constant --
which is what almost every visible artefact in this work traced back to. Three details matter:

- **Consensus border colour.** The card's outermost ring is near-black or near-white and uniform; its
  median is the reference every probe compares against. Measured across 40 donors: median 20, range 0-21.
- **A run requirement, not a single pixel.** On the BOTTOM edge the collector number, artist and copyright
  are printed as white glyphs *on* the black border, so a first-non-border test stops at whichever glyph a
  probe happens to meet. The landing distribution shows it plainly: the largest cluster sits at y=1003-4
  (text) and only the second at y=965 (the real frame edge), so taking the mode without a run requirement
  is worse than a plain median -- sd 16.67 against 7.99. Requiring RUN consecutive non-border pixels
  rejects glyphs, which are a few px tall, and the bottom edge lands at sd 0.73.
- **Sample away from the corners.** The card's corners are rounded, so the border is much thicker there and
  probes land deep. Probing the full span put the top edge at sd 2.20 (range 29-39); the middle SPAN
  fraction brings it back under a pixel.

Per-side sd across 40 donors of one bucket: left 0.51, right 0.58, top 0.56, bottom 0.73.
"""
import numpy as np, collections

MARGIN = 6      # px of card edge to skip; scan crops vary by a pixel or two
THR    = 40     # levels from the border colour that count as "left the border"
RUN    = 8      # consecutive non-border pixels required, to reject text glyphs
NPROBE = 60     # probes per side
SPAN   = 0.70   # fraction of the side to sample, centred, to stay off the rounded corners
CLUSTER = 2     # px; landings within this of the mode are averaged

def border_colour(v, margin=MARGIN):
    ring = np.concatenate([v[margin:margin+8].ravel(), v[-margin-8:-margin].ravel(),
                           v[:, margin:margin+8].ravel(), v[:, -margin-8:-margin].ravel()])
    return float(np.median(ring))

def _probe(line, bc, start, stop, step, thr=THR, run=RUN):
    i = start
    while (i - stop)*step < 0:
        if abs(line[i] - bc) >= thr:
            j, k = i, 0
            while (j - stop)*step < 0 and abs(line[j] - bc) >= thr:
                k += 1; j += step
                if k >= run:
                    return i
        i += step
    return None

def edge(v, side, nprobe=NPROBE, span=SPAN, thr=THR, run=RUN, margin=MARGIN):
    """Position of the border-to-frame transition on one side, or None."""
    bc = border_colour(v, margin); h, w = v.shape
    n = w if side in ("top", "bottom") else h
    lo, hi = margin + (1-span)/2*n, n - margin - (1-span)/2*n
    vals = []
    for t in np.linspace(lo, hi, nprobe).astype(int):
        if side in ("top", "bottom"):
            line = v[:, t]
            r = (_probe(line, bc, margin, h//2, +1, thr, run) if side == "top"
                 else _probe(line, bc, h-margin-1, h//2, -1, thr, run))
        else:
            line = v[t]
            r = (_probe(line, bc, margin, w//2, +1, thr, run) if side == "left"
                 else _probe(line, bc, w-margin-1, w//2, -1, thr, run))
        if r is not None: vals.append(r)
    if not vals: return None
    top = collections.Counter(vals).most_common(1)[0][0]
    return float(np.median([x for x in vals if abs(x - top) <= CLUSTER]))

def frame_box(v, **kw):
    """(top, bottom, left, right) of the inner frame, measured."""
    return tuple(edge(v, s, **kw) for s in ("top", "bottom", "left", "right"))
