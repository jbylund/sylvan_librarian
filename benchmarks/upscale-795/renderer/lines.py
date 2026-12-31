"""Detect text lines by counting dark pixels per row of the cropped text box.

A row MEAN is diluted by the background pixels in the row, so a short line barely dips -- that is what
made a mean-based detector drop short final lines. A COUNT of pixels below a brightness cut is
proportional to the ink in the row instead, so a short line still registers clearly while a gap reads
near zero.

The cut is set relative to the box's own background and ink levels so it adapts to a blurred scan, where
the darkest ink is lighter than on a sharp one. Crop strictly inside the box so the bevel never enters.
"""
import numpy as np

INTERIOR = (660, 950, 78, 676)   # strictly inside the 2015 text box, clear of its bevel
CUT_FRAC = 0.45   # brightness cut, as a fraction of the way from background down to the darkest ink
MIN_PIX  = 4      # dark pixels in a row for it to count as ink
GAP      = 1      # rows of blank tolerated inside one line -- see below, this MUST stay below 3
MIN_H    = 9      # rows; a real line is at least this tall

# On a real 2015 scan consecutive text lines are separated by only 3 fully blank rows (line height
# runs 25-38 at pitch ~38). GAP=4 therefore bridged every one of them and merged whole paragraphs
# into a single run: a 5-line block came back as n=1 with a 227px "pitch", hence size=209. Sharp and
# blurred scans merge identically, so a sharp-vs-blurred agreement check cannot detect this -- it has
# to be validated against the true line count.

def dark_count(img, interior=INTERIOR, cut_frac=CUT_FRAC):
    """Per-row count of dark pixels, plus the row offset."""
    y0, y1, x0, x1 = interior
    r = img[y0:y1, x0:x1].mean(2)
    bg = np.percentile(r, 92)
    ink = np.percentile(r, 0.5)
    if bg - ink < 25:
        return np.zeros(r.shape[0]), y0
    cut = bg - cut_frac*(bg - ink)
    return (r < cut).sum(1).astype(float), y0

SPLIT_AT = 1.45   # a run taller than this many median heights is more than one line, merged

def _split_tall(runs, pitch=None):
    """Split runs that are clearly several merged lines.

    Two text lines can leave no fully blank row between them -- a descender meeting the next line's
    ascender -- so the run-based detector fuses them. It shows up as one run several times the height of
    its neighbours: on 30a's Frozen Shade, whose flavour text is a poem set tight, one run measured 54 px
    against ~26 for the rest. The consequence is not cosmetic: the hint then reports 4 flavour lines where
    the card prints 5, the text cannot be broken into that many lines without overflowing, the whole hint
    is rejected, and the render silently falls back to computed layout with the raw oracle text.
    """
    if len(runs) < 2: return runs
    hs = sorted(b-a+1 for a, b in runs)
    med = hs[len(hs)//2]
    step_ref = pitch or med
    out = []
    for a, b in runs:
        h = b-a+1
        k = int(round(h/step_ref)) if step_ref else 1
        if h > SPLIT_AT*med and k >= 2:
            # Place the parts a PITCH apart, not h/k apart. Equal halves do not line up with the real
            # lines: a 53-row merge of two lines at pitch 31 is line one (a..a+28) and line two
            # (a+31..a+53), so halving it put both halves across the boundary and every measured ink
            # extent came out wrong -- Paralyze's second line measured 534 px where the card's is ~230,
            # and the breaker duly broke the sentence in the wrong place.
            lh = min(med, int(round(step_ref)) - GAP)
            out += [(int(a + i*step_ref), min(int(a + i*step_ref) + lh, b)) for i in range(k)]
        else:
            out.append((a, b))
    return out

def raw_runs(img, interior=INTERIOR, min_pix=MIN_PIX, gap=GAP, min_h=MIN_H, cut_frac=CUT_FRAC):
    """Runs of inked rows, BEFORE any splitting of merged lines.

    The pitch has to be measured on these. `_split_tall` divides a merged run into equal parts, and those
    parts' tops can sit closer together than the true line pitch -- on Paralyze a 53-row merged run became
    two 26-row halves, so the smallest top-to-top diff was 26 against a true pitch of ~31. Since the pitch
    estimator takes the SMALLEST cluster of diffs (paragraph gaps only ever enlarge them), it latched onto
    the split's artefact and reported size 24 instead of 29 -- the "comically small" text on Paralyze.
    Splitting can only ever shrink a diff, never reveal a genuinely smaller pitch, so the unsplit runs are
    the right input.
    """
    cnt, y0 = dark_count(img, interior, cut_frac)
    if not cnt.any(): return []
    m = cnt >= min_pix
    runs = []; s = None; last = None
    for i, v in enumerate(list(m) + [False]):
        if v:
            if s is None: s = i
            last = i
        elif s is not None and i - last > gap:
            if last - s + 1 >= min_h: runs.append((y0+s, y0+last))
            s = None
    return runs

def find_lines(img, interior=INTERIOR, min_pix=MIN_PIX, gap=GAP, min_h=MIN_H, cut_frac=CUT_FRAC):
    """Return [(top, bottom)] in card coords for each text line."""
    runs = raw_runs(img, interior, min_pix, gap, min_h, cut_frac)
    # the pitch must come from the unsplit runs, and the split needs it to place the parts
    d = np.diff([a for a, _ in runs]) if len(runs) > 1 else np.array([])
    d = d[d >= 22]
    pitch = float(np.median(d[d <= d.min()*1.15])) if len(d) else None
    return _split_tall(runs, pitch)

def geometry(img, interior=INTERIOR, **kw):
    ls = find_lines(img, interior, **kw)
    if not ls: return None
    pitch = float(np.median(np.diff([a for a, b in ls]))) if len(ls) > 1 else None
    return dict(n=len(ls), top=ls[0][0], bottom=ls[-1][1], pitch=pitch,
                heights=[b-a+1 for a, b in ls], lines=ls)


def subpixel_tops(img, runs, interior=INTERIOR, min_pix=MIN_PIX, cut_frac=CUT_FRAC):
    """Fractional row of each line's ink top, by interpolating the MIN_PIX crossing.

    A run's top is the first row whose dark-pixel count reaches `min_pix`, so it is quantised to a whole row
    and carries whatever rounding that row boundary happened to fall on. Every baseline inherits that, which
    puts a systematic sub-pixel vertical error on all rendered text. Measuring where the count profile CROSSES
    min_pix, by linear interpolation between the row below threshold and the row above, gives the same quantity
    at sub-pixel resolution -- so `ASC_EM` stays valid and nothing needs recalibrating.

    This matters because the stroke-weight experiment established registration, not ink weight, as the dominant
    text error: adding ink made pixel agreement monotonically worse while the ink-area ratio improved.
    """
    cnt, y0 = dark_count(img, interior, cut_frac)
    if not len(cnt): return [float(a) for a, _ in runs]
    out = []
    for a, b in runs:
        i = int(a) - y0
        if i <= 0 or i >= len(cnt):
            out.append(float(a)); continue
        lo, hi = float(cnt[i-1]), float(cnt[i])
        if hi <= lo:                      # no rising edge to interpolate on
            out.append(float(a)); continue
        frac = (min_pix - lo)/(hi - lo)   # 0 -> the row below already met it, 1 -> only this row does
        out.append(y0 + (i - 1) + float(np.clip(frac, 0.0, 1.0)))
    return out
