"""Build blank frame templates, one per bucket, from donors fetched off our own CDN.

For each bucket: fetch DEPTH donors, register them to each other, median-merge, then rebuild the
title and type bars text-free by filling their traced rounded outline with a per-row plateau sampled
from a ghost-free middle band (derived per bucket, since name and cost widths differ).
"""
import json, sys, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP)
from PIL import Image
from frame_template import ps, fshift, H, W
from fetch_bucket import fetch_bucket
from PIL import ImageFilter

ANCHOR      = (slice(140, 900), slice(16, 50))   # left border strip: pure frame on every card
GHOST_FREE  = 1.5    # a column with less ghost than this carries no text, so its pixels ARE the
                     # background. Preferred over a percentile: on the gold multicolour bar q88 reads
                     # 212 against a true level of 181, because bright highlights drag it up.
PLATEAU_Q   = 65     # fallback percentile when a row has too few ghost-free columns. Lower than 88:
                     # q88 ran +4 to +31 bright, the plain median 4-8 dark.
_UNUSED_Q88 = 88     # per-row percentile of the bar interior = its background level.
                     # Validated against a hand-picked ghost-free band on 10 bar/bucket
                     # pairs: q85-q90 agree to 0.3-1.4 levels, q75 runs low, q99 high.
# The boundary search must not reach the first glyph. Type lines start ~10px inside the bar edge,
# so a symmetric +/-14 window let the trace lock onto a letter for 15 consecutive rows, leaving an
# unfilled wedge of bar (a visible glyph fragment and a step in the cap).
TRACE_OUT   = 11   # px searched OUTSIDE the nominal bar edge
TRACE_IN    = 6    # px searched INSIDE it -- must stay clear of the glyphs
SMOOTH_ROWS = 5    # median filter on the traced outline
CLAMP       = 7    # px the outline may deviate from its own median; beyond that the trace
                   # has left the bar and filling would erase the frame rule
ROW_INSET   = 2    # rows trimmed top and bottom, so the bar's own rules are never filled.
                   # Kept small; the corner problem is handled by EDGE_SLACK instead.
# (was 6, to clear the rounded corners: there the boundary
                   # curves inward fast, the row is nearly all rule, and a trace that lands even 2px
                   # too far left starts the fill on the bright frame OUTSIDE the bar -> a 1px bright
                   # line across the rule. Glyphs sit well inside, so 6 rows costs nothing.
PLATEAU_TOL = 10   # a pixel within this of the row plateau is bar interior, not bevel
EDGE_DROP   = 15   # the plateau crossing must have a pixel this much darker 2px outside it
RUN_LEN     = 10   # consecutive pixels that must sit at plateau for a crossing to count. Without this
                   # a corner row crosses into the bright FRAME outside the bar (also dark->bright)
                   # and the fill erases the rule, leaving a 1px horizontal line across the cap.
EDGE_SLACK  = 3    # px a row's fill start may sit inside the median start. Rows at the rounded
                   # corners otherwise resolve too far out and the fill erases the frame rule.
MAX_BEVEL   = 14   # px; how far in to look for the plateau before giving up
# bar geometry for the 2015 frame, from bucket-2015-artifact/bounds-2015.json
TEXTBOX_2015 = (652, 958, 54, 684)   # interior; background ~247, no legitimately dark structure
INK_DROP  = 30   # levels below a donor's own box background that count as ink
INK_GROW  = 5    # px dilation for anti-aliased edges
MIN_CLEAN = 6    # fewer clean donors than this at a pixel -> fall back to the plain median

BARS_2015 = {"title": dict(y0=53, y1=103, xa=52, xb=698),
             "type":  dict(y0=589, y1=638, xa=52, xb=697)}

def load(p):
    im = Image.open(p).convert("RGB")
    if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32)

def aligned_stack(paths):
    ref = load(paths[0])
    return np.stack([ref] + [fshift(load(p), *ps(ref[ANCHOR].mean(2), load(p)[ANCHOR].mean(2)))
                             for p in paths[1:]]).astype(np.float32)

# --- text box de-ghosting -------------------------------------------------------------------------
# Bottom edge 931, above the P/T box (dark rule at 931, interior 934-981) and the holo stamp (950-976).
# This was set to 931 earlier and silently reverted to 958 when the de-ghosting block was rewritten, which
# reintroduced a defect worth spelling out: `destripe` derives a per-row correction from each row's mean
# over the FULL box width, so with the region reaching 958 the rows from 934 down include the bright P/T
# box, their means sit higher, and the correction subtracts more from those rows ACROSS THE WHOLE CARD.
# The result is a horizontal shading band starting at y~934 running the full width of the text box --
# present on every creature bucket (worst row step 10-16 levels) and absent on every non-creature one
# (0.17), which is exactly the signature to look for if it comes back.
TEXTBOX_IN   = (652, 931, 60, 692)   # box interior, inside the bevel, above the P/T box and stamp
TEXTBOX_K    = 4.0   # strong seed: a donor stops voting this many texture-sigma below its background
TEXTBOX_KW   = 1.0   # weak: grown into, but only where connected to a strong seed
TEXTBOX_HYST = 14    # growth iterations
DESTRIPE_R   = 30    # rows; only used by destripe(), which is no longer applied
TEXTBOX_FEATHER = 30 # rows; fade the de-ghosting out above its bottom edge
TEXTBOX_DEG  = 3     # degree of the background surface
TEXTBOX_KEEPQ = 60   # percentile of pixels the surface is fitted to
TEXTBOX_MIN  = 6     # clean samples needed at a pixel before falling back

# The P/T box needs de-ghosting too, and for the same reason as the text box: every donor's digits sit on
# a shared baseline and cap height, so the median preserves them. Measured on the R/pt/stamp template, the
# row mean drops 47 levels at y=958 -- that edge is the top of the donors' ghost digits, not a processing
# artefact. It reads as the box being semi-transparent, because our digits are drawn over a legible
# "3/3" from the donor pool. Box interior measured on 13 creature cards: y 934-981, x 585-692.
# Bounds measured on 13 creature cards from rows deep inside the box (955-975), so the text box above
# cannot contaminate the horizontal search: interior x 582-702 (right edge sd 0.8), bottom rule 982, top
# rule 931 from the centre column profile. The first version stopped at x=691 and left an 11px strip down
# the RIGHT side un-de-ghosted -- which is where the leftover artefacts were, in the box's upper right.
# Full measured extent, so no strip of the box is left untreated. The traced lozenge reaches x=703 at
# mid-height and the bottom rule sits at y=982; the previous (934, 981, 584, 702) left 1-2 px of real box
# outside the region on every side, and since the recolour offset is 10-20 levels that untouched strip
# read as a hard vertical line down the right edge.
PT_BOX_IN = (933, 983, 581, 704)
PT_RADIUS = 8     # px; the P/T box is a LOZENGE, not a rectangle -- its left and right ends are rounded

def pt_mask(box=PT_BOX_IN, radius=PT_RADIUS):
    """Per-row extent of the P/T box, with its rounded ends cut off the rectangle.

    Traced by flood fill from a seed inside the box on 13 creature cards: the right edge ramps 699 -> 703
    over rows 934-946, holds 703, then 703 -> 696 over 960-981, i.e. a corner radius of about 8 px. A
    plain rectangle therefore reaches outside the box at all four corners, which is where the leftover
    artefacts in the box's upper right were.

    Walking outward from the box centre cannot trace this -- the digits are dark, so the walk stops on the
    first glyph. Flood fill goes around them because they are holes inside the component. It does leak
    left on rows above ~958: there is no dark rule between the P/T box and the text box there, since the
    text box's bottom-right corner is only cut away below that. The upper-left boundary is genuinely
    ambiguous, so the left edge is left flat and slightly inside.
    """
    y0, y1, x0, x1 = box
    rows = {}
    for y in range(y0, y1):
        inset = max(0, radius - (y - y0), radius - (y1 - 1 - y))
        rows[y] = (x0 + inset, x1 - inset)
    return rows
BG_SPREAD    = 30    # levels; residuals shallower than this are treated as background, for sigma

def _bg_surface(v, deg=TEXTBOX_DEG, keep_q=TEXTBOX_KEEPQ):
    """A donor's own text box background: a low-order surface fitted only to its brighter pixels.

    Three earlier estimates all failed, each in an instructive way:
      - a 24px Gaussian blur of the donor: blurs straight THROUGH the text, and a text line is a large
        dark region, so the "background" sinks by 23 levels on average (32 at ink pixels) exactly in the
        rows that contain text. The ink test then under-flags where ink is densest.
      - a per-row high percentile: cannot represent a box with a horizontal gradient. Mystic Gate runs
        gold to blue across the box, so a row constant flags the darker side of the gradient as ink
        along every row.
      - two-pass normalised convolution: pass 1's rough mask inherits the gradient error, so pass 2
        biases the background bright on the dark side and the final mask flags even more of it.

    A low-order surface follows the box's gradient but has too few degrees of freedom to follow a
    glyph, and fitting only above a percentile keeps text and watermarks out of the fit entirely.
    """
    yy, xx = np.mgrid[0:v.shape[0], 0:v.shape[1]].astype(np.float32)
    yy /= v.shape[0]; xx /= v.shape[1]
    terms = [np.ones_like(xx)]
    for p_ in range(1, deg+1):
        for k in range(p_+1):
            terms.append((xx**(p_-k))*(yy**k))
    A = np.stack(terms, -1)
    ok = v > np.percentile(v, keep_q)
    coef, *_ = np.linalg.lstsq(A[ok], v[ok], rcond=None)
    return A @ coef

def _hysteresis(strong, weak, iters=TEXTBOX_HYST):
    """Grow the strong mask into connected weak pixels only.

    Not the same as dilation, which expands blindly by a fixed radius into genuinely clean area and
    measured worse. A glyph's soft halo is spatially coherent and touches a stroke; an isolated texture
    dip has no strong neighbour, so it is never picked up.
    """
    m = strong.copy()
    for _ in range(iters):
        g = np.asarray(Image.fromarray((m*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)),
                       dtype=np.uint8) > 128
        n = g & weak
        if (n == m).all(): break
        m = m | n
    return m

def _lowf(a, r):
    """Gaussian per channel on float data. PIL cannot blur mode 'F', so scale into uint8 and back."""
    o = np.empty_like(a, dtype=np.float32)
    for c in range(a.shape[2]):
        lo, hi = float(a[..., c].min()), float(a[..., c].max())
        sc = 255.0/max(hi-lo, 1e-6)
        q = np.asarray(Image.fromarray(((a[..., c]-lo)*sc).astype(np.uint8))
                       .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
        o[..., c] = q/sc + lo
    return o

def _smooth1d(v, r):
    k = int(r)*6+1
    x = np.arange(k) - k//2
    w = np.exp(-(x*x)/(2.0*r*r)); w /= w.sum()
    return np.convolve(np.pad(v, (k//2, k//2), mode="reflect"), w, "valid")

def destripe(a, box, r=DESTRIPE_R):
    """Remove band structure finer than r from the box, along rows then columns.

    What survives de-ghosting is a coherent ~1 level darkening of whole text BANDS, not of strokes. The
    true background has no reason to vary at that amplitude in a text-line pattern, while the box's own
    gradient is smooth, so subtracting each profile's deviation from its own smooth trend removes the
    banding and leaves the gradient and the isotropic texture.
    """
    y0, y1, x0, x1 = box
    out = a.copy()
    for axis in (0, 1):
        sub = out[y0:y1, x0:x1]
        prof = sub.mean(axis=1 if axis == 0 else 0)
        corr = np.stack([prof[:, c] - _smooth1d(prof[:, c], r) for c in range(3)], -1)
        out[y0:y1, x0:x1] = sub - (corr[:, None, :] if axis == 0 else corr[None, :, :])
    return out

def _ink_mask(v, k=TEXTBOX_K, kw=TEXTBOX_KW):
    """Where this donor carries ink, watermark or any other darkening.

    The threshold is k sigma below the fitted background, with sigma the donor's OWN parchment texture
    spread (robust, from the MAD of the shallow residuals). An absolute delta cannot work: the texture
    has sd 5-7, so the delta=10 used earlier flagged roughly 30% of pure background -- keeping only the
    bright half of the texture at every pixel, which re-introduces text-correlated structure and is why
    a MORE accurate background scored WORSE at that delta. At 4 sigma the separation is clean: ink cores
    and watermarks sit 40+ levels down, texture within 3 sigma.
    """
    bg = _bg_surface(v)
    r = bg - v
    shallow = r[np.abs(r) < BG_SPREAD]
    sigma = 1.4826*np.median(np.abs(shallow - np.median(shallow))) if shallow.size else 5.0
    sg = max(sigma, 2.0)
    return _hysteresis(r > k*sg, r > kw*sg), sigma

def deghost_textbox(blank, stack, box=TEXTBOX_IN, k=TEXTBOX_K, min_clean=TEXTBOX_MIN):
    """Per pixel: drop every donor sample carrying ink, then take the MEAN of the rest.

    The plain median cannot clear rules text -- per-pixel ink coverage runs 10-45%, so the median sample
    is often inked. Readable ghost words survive, worst in the land buckets where oracle text is highly
    repetitive ("{T}: Add {W}.") and lands in the same place donor after donor.

    Mean, not median, over the survivors: ink is already excluded, so there is nothing left for a median
    to be robust against, and with ~30 clean samples the mean's variance is sigma^2/n against the
    median's ~1.57 sigma^2/n.

    Rejected: a fixed high percentile (q88) across all donors, taking the level back from the median
    because it brightens. A fixed order statistic reaches the same distance into the distribution
    however few samples are inked, so it over-brightens where coverage is low and under-cleans where it
    is high. Also rejected: jittering donors so glyph positions decorrelate -- that changes WHICH donors
    carry ink at a pixel but not the FRACTION that do, and an order statistic depends only on the
    fraction.
    """
    y0, y1, x0, x1 = box
    sub = stack[:, y0:y1, x0:x1].astype(np.float32)
    keep = np.empty(sub.shape[:3], dtype=bool)
    for i in range(sub.shape[0]):
        ink, _ = _ink_mask(sub[i].mean(2), k)
        keep[i] = ~ink
    cnt = keep.sum(0)
    m = np.where(keep[..., None], sub, np.nan)
    with np.errstate(all="ignore"):
        m = np.where(np.isnan(m).all(0), 0.0, m)
        out = np.nanmean(m, 0)
    thin = cnt < min_clean           # too few clean samples -> a high percentile of everything
    if thin.any():
        hi = np.percentile(sub, 88, axis=0)
        out[thin] = hi[thin]
    res = blank.copy()
    # Feather the bottom edge into the untouched rows below. Any region-limited operation that changes a
    # level is a step at its own boundary, and this boundary runs the full width of the text box, so it
    # reads as a horizontal line. Removing destripe took the step from 11.0 to 3.4 levels on creature
    # buckets; the remainder is this one.
    n = y1 - y0
    w = np.ones(n, np.float32)
    f = min(TEXTBOX_FEATHER, n)
    if f > 1: w[n-f:] = np.linspace(1.0, 0.0, f, dtype=np.float32)
    w = w[:, None, None]
    res[y0:y1, x0:x1] = blank[y0:y1, x0:x1]*(1.0-w) + out*w
    # destripe() is deliberately NOT applied any more. It removed band-level ghost from the merged text
    # box, but the gradient fill now replaces that interior with a surface synthesised from the scan, which
    # cannot carry ghost at all -- so its only remaining effect was its own region boundary. A per-row
    # offset applied inside a region and not outside it is a step at the edge by construction, and since
    # that edge spans the full box width it read as a horizontal shading line across the text box. Kept in
    # the module because it is still the right tool if a region's own pixels are ever the final output.
    return res

PT_BEVEL = 5      # px inset from the traced edge, so the box's own bevel and highlight survive
PT_LOWPASS = 12   # px; scale separating the box's structure (rule, bevel) from its colour
PT_HOLD  = 12     # px; keep the template FULLY over this band from the edge -- the box's dark outline
                  # rule and its bevel highlight live here -- measured at 7-11 px in from the traced edge,
                  # so a hold of 5 left the rule inside the RAMP and blended it ~43% toward the smooth fit,
                  # leaving it at 45% of the printed depth. The digits sit 39-84 px in, so a hold of 12
                  # preserves the rule and still hands the whole digit area to the fit.
                  # With a ramp starting at the outermost pixel,
                  # alpha at the rule was only 0.71, so the rule was blended 29% toward the smooth fit and
                  # washed out: the rebuilt box ran interior colour straight into the border with no rule
                  # at all, which is what read as a hard vertical transition at the right edge.
PT_BAND  = 7      # px; width of the alpha ramp inward, after the hold band

def pt_alpha(box=PT_BOX_IN, band=PT_BAND, hold=PT_HOLD):
    """How much of the TEMPLATE to keep, per pixel of the P/T box: 1 at the traced edge, 0 well inside.

    This is the compositing form of the same idea as the text box: structure comes from the bucket at
    high resolution, colour comes per card from the scan. The template's rounded ends, bevel and highlight
    are structure and must survive; its interior carries the donors' ghost digits and must not. A hard
    inset switches between the two abruptly at a fixed 5 px, which both clips the radius and leaves a
    step; a ramp over `band` px keeps the full edge and blends out where only ghost remains.
    """
    y0, y1, x0, x1 = box
    rows = pt_mask(box)
    a = np.zeros((y1-y0, x1-x0), np.float32)
    for y, (L, R) in rows.items():
        dv = min(y - y0, y1 - 1 - y)
        for x in range(max(L-x0, 0), max(R-x0, 0)):
            d = min(x - (L-x0), (R-x0) - x, dv)
            a[y-y0, x] = 1.0 if d <= hold else np.clip((band - (d-hold))/float(band), 0.0, 1.0)
    return a

PT_ANCHOR = (slice(925, 995), slice(575, 712))   # the P/T box and its surround

def relocal(stack, anchor):
    """Re-register the stack on a LOCAL anchor before merging that region.

    `aligned_stack` estimates one translation per donor from ANCHOR, the left border strip, 670 px away.
    Re-anchoring on the box's own surround tightens the residual scatter of its right-edge rule from
    sd 0.92 to sd 0.79 px. A marginal gain, kept because it costs nothing.

    NOT because scans differ in scale -- they do not. Every donor arrives from the CDN at exactly
    745x1040, so scale is identical by construction. An earlier note here claimed 4 px of scale variation;
    that came from measuring the card's implied width via two edge detectors whose own sd is ~0.5 px each,
    so an implied-width sd of 0.73 is precisely their combined noise and no evidence of anything.
    """
    ref = stack[0]
    out = [ref]
    for i in range(1, stack.shape[0]):
        out.append(fshift(stack[i], *ps(ref[anchor].mean(2), stack[i][anchor].mean(2))))
    return np.stack(out).astype(np.float32)

def deghost_pt(blank, stack, box=PT_BOX_IN, anchor=PT_ANCHOR):
    """Replace the P/T box interior with a smooth surface fitted to its non-digit pixels.

    A masked mean does not work here, and fails more visibly than in the text box. Every donor's digits
    sit in the same place with a shared baseline and cap height, so coverage at those pixels is high;
    excluding the dark samples then biases the survivors BRIGHT, and the dark ghost becomes a legible
    embossed one -- "3/3" was still readable on the artifact bucket after masking.

    A low-order surface cannot represent a digit at all, in either direction. It has enough freedom for
    the box's real content, which is a smooth vertical shading, and the bevel is preserved by insetting
    PT_BEVEL px from the traced edge rather than fitting over it.

    Two colours are NOT needed: measured across 13 creature cards, the box's left-to-right colour
    difference is 3.0 levels median and 13 at worst, against 20-117 for a text box that genuinely has a
    gradient. One tint plus vertical shading is the whole description.
    """
    y0, y1, x0, x1 = box
    # relocal() is deliberately NOT used. Re-registering the stack on the box's own surround tightened the
    # rule's scatter from sd 0.92 to 0.79 px -- marginal -- but it registers the BOX against a different
    # reference than the surrounding frame, which is registered on the left border strip. The box then sits
    # a couple of px off its own frame: a visible notch at the box's top-left corner and an overhang at the
    # right. A seam costs far more than 0.13 px of scatter buys.
    res = blank.copy()
    # Re-merge the locally-registered donors with each one's INK EXCLUDED, not a plain median. A plain
    # median preserves the digits at full strength -- every donor's sit on a shared baseline -- and the
    # alpha band then keeps precisely that, so a ghost "2" stayed legible behind our "/1" on Birds of
    # Paradise. The surface fit only cleans where alpha < 1, which the digits' top (5 px clearance) and
    # right (10 px) edges fall outside. Neither distance nor magnitude can separate the ghost from the
    # box's own rule here: the rule sits 7-11 px in from the ends, and the ghost's p95 deviation from the
    # fit (134-178) exceeds the rule band's p75 (81-95). So the ghost has to be gone before blending.
    sub0 = stack[:, y0:y1, x0:x1].astype(np.float32)
    keep0 = np.empty(sub0.shape[:3], dtype=bool)
    for i in range(sub0.shape[0]):
        ink0, _ = _ink_mask(sub0[i].mean(2))
        keep0[i] = ~ink0
    cnt0 = keep0.sum(0)
    m0 = np.where(keep0[..., None], sub0, np.nan)
    with np.errstate(all="ignore"):
        m0 = np.where(np.isnan(m0).all(0), 0.0, m0)
        merged = np.nanmean(m0, 0)
    thin0 = cnt0 < TEXTBOX_MIN
    if thin0.any():
        hi0 = np.percentile(sub0, 88, axis=0)
        merged[thin0] = hi0[thin0]
    res[y0:y1, x0:x1] = merged
    sub = res[y0:y1, x0:x1].astype(np.float32)
    rows = pt_mask(box)
    inside = np.zeros(sub.shape[:2], bool)
    for y, (a, b) in rows.items():
        inside[y-y0, max(a-x0+PT_BEVEL, 0):max(b-x0-PT_BEVEL, 0)] = True
    if inside.sum() < 200:
        return res
    v = sub.mean(2)
    ink, _ = _ink_mask(v)
    ink = np.asarray(Image.fromarray((ink*255).astype(np.uint8))
                     .filter(ImageFilter.MaxFilter(7)), dtype=np.float32) > 128
    fitpx = inside & ~ink
    if fitpx.sum() < 150:
        fitpx = inside
    yy, xx = np.mgrid[0:sub.shape[0], 0:sub.shape[1]].astype(np.float32)
    yy /= sub.shape[0]; xx /= sub.shape[1]
    A = np.stack([np.ones_like(xx), yy, yy*yy, xx, xx*yy], -1)
    fit = np.empty_like(sub)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A[fitpx], sub[..., c][fitpx], rcond=None)
        # Clamp to the range of the pixels actually fitted. The surface's domain is the interior, but it
        # gets evaluated out at the box boundary, where a quadratic extrapolates past anything real: it
        # reached 255 at the right edge and flattened the box's dark outline rule from the printed card's
        # 84 to 218, which is what left the edge looking like a hard transition with no rule.
        lo, hi = sub[..., c][fitpx].min(), sub[..., c][fitpx].max()
        fit[..., c] = np.clip(A @ coef, lo, hi)

    # ADD the template's structure to the fitted colour; do not cross-fade the two. Cross-fading blends
    # two signals whose levels differ, so the alpha boundary itself becomes a visible vertical band just
    # inside the rule. Here the LEVEL is always the fit, so no boundary can show, while alpha selects
    # where the template's high-frequency structure -- the dark outline rule and the bevel highlight --
    # is layered on top. That is the compositing form: structure over colour.
    keep = np.zeros(sub.shape[:2], bool)
    for y, (a_, b_) in rows.items():
        keep[y-y0, max(a_-x0, 0):max(b_-x0, 0)] = True
    # Cross-fade, so at alpha 1 the template passes through UNCHANGED and its rule and bevel survive
    # exactly. The earlier "fit + alpha*(sub - lowpass)" form layered structure onto the fit everywhere,
    # which meant the fit's overshoot reached the boundary too. With the fit clamped, the levels agree
    # where they meet, so the fade shows no band.
    al = pt_alpha(box)[..., None]
    comp = al*sub + (1.0 - al)*fit
    sub[keep] = comp[keep]
    res[y0:y1, x0:x1] = np.clip(sub, 0, 255)
    return res

def merge(paths):
    return np.median(aligned_stack(paths), 0).astype(np.float32)

def _medfilt(v, k=SMOOTH_ROWS):
    p = np.pad(v, k//2, mode="edge")
    return np.array([np.median(p[i:i+k]) for i in range(len(v))])

def trace(g, y0, y1, xa, xb):
    """Per-row bar boundary. The window is asymmetric so it cannot reach the first glyph."""
    L = np.zeros(y1-y0); R = np.zeros(y1-y0)
    for i, y in enumerate(range(y0, y1)):
        row = g[y]
        a, b = xa-TRACE_OUT, xa+TRACE_IN
        L[i] = a + np.argmax(np.abs(np.gradient(row[a:b])))
        a, b = xb-TRACE_IN, xb+TRACE_OUT
        R[i] = a + np.argmax(np.abs(np.gradient(row[a:b])))
    L, R = _medfilt(L), _medfilt(R)
    L = np.clip(L, np.median(L)-CLAMP, np.median(L)+CLAMP)
    R = np.clip(R, np.median(R)-CLAMP, np.median(R)+CLAMP)
    return L, R

def ghost_profile(img, y0, y1, x0, x1):
    band = img[y0:y1, x0:x1].mean(2)
    ref = np.percentile(band, 90, axis=1, keepdims=True)
    return np.clip(ref-band, 0, None).mean(0)

def fill_bar(img, y0, y1, xa, xb):
    """Rebuild a bar text-free: fill its traced rounded outline with the row's own background level.

    Removes the name and mana cost (title bar) or the type line and set symbol (type bar) in one pass.
    Filling to the traced outline rather than a bounding box keeps the rounded caps; starting the fill
    at the plateau rather than the boundary keeps the inner bevel.

    KNOWN LIMIT: the level is a per-row CONSTANT, but the bar interior carries a horizontal vignette
    (~196 near the cap against ~222 mid-bar). So the fill is slightly wrong within ~25px of each cap,
    which is why 3 corner rows still lose their rule. Fixing that needs a 2D background model; two
    attempts at one (a run-length crossing guard, and interpolating across the inked columns) both made
    things worse and were reverted.
    """
    out = img.copy()
    y0, y1 = y0+ROW_INSET, y1-ROW_INSET
    L, R = trace(img.mean(2), y0, y1, xa, xb)
    lo, hi = int(round(L.max()))+2, int(round(R.min()))-2
    gp = ghost_profile(img, y0, y1, xa, xb)
    clean = np.where(gp < GHOST_FREE)[0] + xa
    clean = clean[(clean > lo) & (clean < hi)]
    if len(clean) >= 12:
        plateau = img[y0:y1, clean].mean(1)      # true background; a percentile runs bright
    else:
        plateau = np.percentile(img[y0:y1, lo:hi], PLATEAU_Q, axis=1)
    lum = img.mean(2)
    A = np.zeros(y1-y0, int); Bx = np.zeros(y1-y0, int)
    for i, y in enumerate(range(y0, y1)):
        thr = plateau[i].mean() - PLATEAU_TOL
        a0 = int(round(L[i]))+2; a = None
        for x in range(a0, a0+MAX_BEVEL):
            if lum[y, x] >= thr and lum[y, x-2] < thr-EDGE_DROP: a = x; break
        A[i] = a0+MAX_BEVEL//2 if a is None else a
        b0 = int(round(R[i]))-2; b = None
        for x in range(b0, b0-MAX_BEVEL, -1):
            if lum[y, x] >= thr and lum[y, x+2] < thr-EDGE_DROP: b = x; break
        Bx[i] = b0-MAX_BEVEL//2 if b is None else b
    A = np.maximum(A, int(np.median(A))-EDGE_SLACK)
    Bx = np.minimum(Bx, int(np.median(Bx))+EDGE_SLACK)
    for i, y in enumerate(range(y0, y1)):
        if Bx[i] > A[i]: out[y, A[i]:Bx[i]+1] = plateau[i]
    return out, (lo, hi)

def build(bucket, outdir, depth=40):
    donors = fetch_bucket(tuple(bucket), outdir, depth=depth)
    if len(donors) < 8:
        print(f"  SKIP {bucket}: only {len(donors)} donors"); return None
    st = aligned_stack([d["path"] for d in donors])
    blank = np.median(st, 0).astype(np.float32)
    raw = blank.copy(); bands = {}
    for name, b in BARS_2015.items():
        blank, cb = fill_bar(blank, **b); bands[name] = cb
    # NOTE: clean_textbox() is deliberately NOT applied. Measured across six buckets it improves the
    # text box residual on two (9.44->7.80, 9.05->7.90) and worsens four (e.g. 3.40->3.54), because
    # dropping ~6 of 40 samples costs more in noise than the ink removal buys. Kept for reference.
    return dict(blank=blank, raw=raw, n=len(donors), bands=bands, donors=donors)
