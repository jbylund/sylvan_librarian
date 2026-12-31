"""One implementation of "where does a frame region begin and end, and how do we paint it".

Almost every visible artefact in this work came from region handling, and each was fixed separately, in
its own code, with its own constants -- then several came back. The recurring failures, all measured:

  1. **Bounds a few px wrong.** The text box fill reached into the holo stamp (8 rows x 84 cols) and the
     P/T box (25 x 109); `PT_BOX_IN` stopped 11 px short of the box's right edge, leaving an
     un-de-ghosted strip that read as the "upper right artefacts".
  2. **Rectangles for rounded shapes.** The P/T box is a lozenge with an ~8 px corner radius, so a
     rectangle reaches outside it at all four corners.
  3. **Hard edges between differently-derived signals.** A level change confined to a region is a step at
     its own boundary. `destripe` put a 10-16 level band across the full text box width; a keep-out
     rectangle showed as a patch; an alpha ramp starting at the outermost pixel washed out the box's
     outline rule.
  4. **Cleaning instead of replacing.** Excluding donors' ink biases the survivors bright, so a cleaned
     region grows an inverse ghost -- a phantom digit *lighter* than its background. A synthesised
     surface cannot represent a glyph in either direction, which is why the text box has no ghost.

So a region here is: a measured box, a corner radius, per-axis insets that keep the paint off the rules
and bevels, and a feather. Painting is always fit-a-surface-to-the-scan-and-blend, never clean-in-place.
"""
import numpy as np
from PIL import Image, ImageFilter
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Region:
    """A frame region. All bounds are measured, never guessed -- see the callers for provenance.

    Not every region is rounded and not every edge wants feathering, so both are per-region:

    - `radius` 0 is a plain rectangle. The text box is one; the P/T box is a lozenge.
    - `edges` names the edges whose paint fades out. The text box fades only its BOTTOM, because that is
      the only side that meets a differently-derived signal; its other three sides sit against the box's
      own bevel, which the paint should reach. The P/T box fades all four, because rules run all the way
      round it.
    """
    name: str
    bounds: tuple                  # (y0, y1, x0, x1), y1/x1 exclusive
    radius: int = 0                # corner radius; 0 for a rectangle
    inset_y: int = 0               # rows kept off the paint at top and bottom (rules live there)
    inset_x: int = 0               # cols kept off the paint at each end
    feather: int = 3               # px the paint ramps over, inward from the inset boundary
    edges: tuple = ("top", "bottom", "left", "right")   # which edges fade
    occluders: tuple = ()          # regions that sit ON TOP of this one and must never be painted over
    kind: str = "rect"             # "rect" (optionally with rounded ends) or "ellipse"

    @property
    def shape(self):
        y0, y1, x0, x1 = self.bounds
        return y1 - y0, x1 - x0


def extents(r: Region):
    """Per-row (left, right) of the region: a rounded rectangle, or an ellipse inscribed in the bounds.

    The holo stamp is a true ellipse, not a lozenge, so the shape is per-region as well. Everything
    downstream -- masks, alpha, occlusion -- is written against per-row extents and needs no changes.
    """
    y0, y1, x0, x1 = r.bounds
    rows = {}
    if r.kind == "ellipse":
        cy, cx = (y0 + y1 - 1)/2.0, (x0 + x1 - 1)/2.0
        ry, rx = (y1 - 1 - y0)/2.0, (x1 - 1 - x0)/2.0
        for y in range(y0, y1):
            t = 1.0 - ((y - cy)/max(ry, 1e-6))**2
            if t <= 0:
                rows[y] = (int(round(cx)), int(round(cx)))
                continue
            half = rx*np.sqrt(t)
            rows[y] = (int(np.ceil(cx - half)), int(np.floor(cx + half)) + 1)
        return rows
    for y in range(y0, y1):
        i = max(0, r.radius - (y - y0), r.radius - (y1 - 1 - y))
        rows[y] = (x0 + i, x1 - i)
    return rows


def mask(r: Region, inset=True):
    """Boolean coverage of the region: its own shape, shrunk by its insets, minus anything on top of it.

    Occluders are what makes this composable. Painting a region in isolation and trusting it runs last is
    how the bottom-line repaint erased the lower half of the holo stamp and the bottom of the P/T box --
    those columns were excluded from the layout DETECTION but not from the fill.
    """
    y0, y1, x0, x1 = r.bounds
    h, w = r.shape
    m = np.zeros((h, w), bool)
    for y, (a, b) in extents(r).items():
        i = y - y0
        if inset and (i < r.inset_y or i >= h - r.inset_y):
            continue
        lo = max(a - x0 + (r.inset_x if inset else 0), 0)
        hi = max(b - x0 - (r.inset_x if inset else 0), 0)
        if hi > lo:
            m[i, lo:hi] = True
    for occ in r.occluders:
        om = mask(occ, inset=False)
        oy0, oy1, ox0, ox1 = occ.bounds
        for yy in range(max(oy0, y0), min(oy1, y1)):
            row = om[yy - oy0]
            for xx in np.nonzero(row)[0]:
                gx = ox0 + xx
                if x0 <= gx < x1:
                    m[yy - y0, gx - x0] = False
    return m


def alpha(r: Region):
    """Paint weight: 0 at each feathered edge's inset, ramping to 1 over `feather` px inward.

    Computed geometrically from per-edge distances, NOT by blurring the mask. Blurring looks equivalent and
    is not: on a region with no inset the mask is uniformly true, a blur of it returns 1 everywhere, and the
    feather silently vanishes -- which put the 16-level band straight back across the text box.

    Edges not listed in `r.edges` impose no ramp, so the paint runs right to them.
    """
    y0, y1, x0, x1 = r.bounds
    h, w = r.shape
    ext = extents(r)
    f = max(r.feather, 1)
    d = np.full((h, w), np.inf, np.float32)
    cols = np.arange(w, dtype=np.float32)
    for y in range(y0, y1):
        i = y - y0
        a_, b_ = ext[y]
        la, lb = a_ - x0, b_ - x0                     # this row's extent in local coords
        per = []
        if "top" in r.edges:    per.append(i - r.inset_y)
        if "bottom" in r.edges: per.append((h - 1 - i) - r.inset_y)
        if "left" in r.edges:   per.append(cols - (la + r.inset_x))
        if "right" in r.edges:  per.append((lb - 1 - r.inset_x) - cols)
        if not per:
            d[i] = np.inf
        else:
            row = np.full(w, np.inf, np.float32)
            for p in per:
                row = np.minimum(row, np.asarray(p, np.float32) if np.ndim(p) else np.full(w, p, np.float32))
            d[i] = row
    a = np.clip((d + 1.0)/float(f), 0.0, 1.0)
    return np.where(mask(r, inset=False), a, 0.0).astype(np.float32)


def _non_ink(v, grow=9):
    """Pixels of a region that are not glyph ink, found spatially.

    A brightness percentile does not work: on a two-tone box it keeps only the brighter side, which made
    the text box's left/right tint unidentifiable and fitted every card a single flat colour.
    """
    from build_templates import _ink_mask
    ink, _ = _ink_mask(v)
    if grow > 1:
        ink = np.asarray(Image.fromarray((ink*255).astype(np.uint8))
                         .filter(ImageFilter.MaxFilter(grow)), dtype=np.uint8) > 128
    return ~ink


def paint(template, scan, r: Region, basis, grain=None, min_fit=120):
    """Fit `basis` to the scan's non-ink pixels inside `r` and blend it over the template.

    The fit is CLAMPED to the range of the pixels it saw. Its domain is the region interior but it gets
    evaluated out to the edge, where an unclamped quadratic overshot to 255 and flattened the P/T box's
    outline rule from a depth of 110 to 33.
    """
    y0, y1, x0, x1 = r.bounds
    out = template.astype(np.float32).copy()
    tgt = out[y0:y1, x0:x1]
    sc = scan[y0:y1, x0:x1].astype(np.float32)
    h, w = r.shape

    a = alpha(r)
    core = mask(r, inset=True)
    if core.sum() < min_fit:
        return out
    fitpx = core & _non_ink(sc.mean(2))
    if fitpx.sum() < min_fit:
        fitpx = core

    A = basis(h, w)
    fit = np.empty_like(sc)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A[fitpx], sc[..., c][fitpx], rcond=None)
        lo, hi = sc[..., c][fitpx].min(), sc[..., c][fitpx].max()
        fit[..., c] = np.clip(A @ coef, lo, hi)
    if grain is not None:
        fit = fit + grain

    a3 = a[..., None]
    out[y0:y1, x0:x1] = np.clip(tgt*(1.0 - a3) + fit*a3, 0, 255)
    return out


# --- bases -------------------------------------------------------------------------------------------
# Which basis a region takes is a measured property of that region, not a default.

TINT_X0 = 0.50     # transition centre as a fraction of width. Measured 0.50-0.55 on every text box with
                   # a real gradient, sd 0.02 -- so #608's centred transition is right.
TINT_W  = 32.0     # tanh half-width in px. Swept on real cards: 24 -> rms 1.96, 32 -> 1.74, 48 -> 2.04.

def basis_tint(h, w):
    """Left tint + right tint: a tanh step. Six numbers per card, which is the whole description.

    A polynomial in x is the wrong basis -- the real transition spans ~11% of the box width and a
    quadratic stretched over the box necessarily smears it. Rms error against the printed card over
    non-ink pixels, on the cards that have a gradient: linear 7.50, quadratic 7.40, tanh 1.74.
    """
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    step = np.tanh((xx - TINT_X0*w)/TINT_W)
    return np.stack([np.ones_like(step), step], -1)


def basis_shade(h, w):
    """One colour plus vertical shading. No horizontal term: the P/T box's left-to-right difference is
    3.0 levels median across 13 cards, against 20-117 for a text box that genuinely has a gradient."""
    yy = np.mgrid[0:h, 0:w][0].astype(np.float32)/max(h, 1)
    return np.stack([np.ones_like(yy), yy, yy*yy], -1)


# --- the 2015 frame's regions ------------------------------------------------------------------------
# Text box: the FLAT PARCHMENT INTERIOR, measured by walking inward from outside the box until the bevel
# gives way to flat level, on 12 high-res cards: y 655-955, x 57-684.
#
# The previous (652, 931, 60, 692) was wrong on three sides at once, and each error was visible:
#   right  692 vs 684 -- painted 8 px PAST the interior, erasing the box's right border (Serra Angel)
#   bottom 931 vs 955 -- left 24 rows of parchment unpainted, so the merge's ghost showed through; worst on
#                        a basic land, whose box is otherwise empty and hides nothing (Swamp)
#   left   60 vs 57.5 -- left 2 px unpainted (Sol Ring)
# The bevel itself is legitimate frame structure and comes from the template, so the paint stops at the
# interior and feathers over 3 px rather than reaching for the edge.
TEXTBOX = Region("textbox", (655, 956, 57, 685), radius=0, feather=3)

def textbox(has_pt=False):
    """The P/T box intrudes into the text box's lower right, so it occludes it on creatures."""
    return Region(**{**TEXTBOX.__dict__, "occluders": (PT_BOX,) if has_pt else ()})

# P/T box: traced by flood fill on 13 creature cards -- right edge ramps 699->703 over rows 934-946, holds,
# then 703->696 over 960-981, an ~8 px radius. Digit ink sits at y 938-969, x 614-693, so clearances are
# top 5 px, bottom 13, right 10, left 33, while the outline rule sits 7-11 px in from the ends and at
# y 931-933 / 982. inset_y=4 clears the top and bottom rules and still covers the digits; inset_x=12 stays
# off the end rules and deliberately leaves the digits' last column, erring toward shrinking.
# feather 2 with inset_y 3: alpha is 0 within 3 px of the top and bottom rules and 1 by 5 px, which is
# exactly the digits' top clearance -- a wider ramp leaves their tops unpainted and the ghost legible.
PT_BOX = Region("pt_box", (933, 983, 581, 704), radius=8, inset_y=3, inset_x=12, feather=2)

# The holo stamp is a true ellipse. Bounds measured by differencing each bucket's stamped template against
# its plain one -- the two are 40-donor merges of the identical frame and differ only by the stamp, which no
# brightness threshold can isolate because the stamp's top half lies over the light text box:
#   y 940-985, x 341-404, i.e. 65 x 46 centred on (962.5, 372.5).
# An earlier (949, 977, 329, 415) was short 9 px at the bottom and 9 at the top, which is why the repaint
# kept clipping it.
#
# It is no longer preserved from the merge; it is REPAINTED from a single high-res scan. Averaging 40 donors
# smears it: measured stamp detail 12.00 on the merged template against 27.18 on the sharpest single scan,
# so one sprite is 2.27x sharper AND correct for every stamped card, since the stamp is identical on all of
# them.
# The stamp's BRIGHT PATTERNED INTERIOR only; the dark well around it is frame and comes from the template.
# Bounds measured per row on both a high-res source and a 30a target, in rows that exclude the text box:
# the oval is x 341-404 (63 wide) with its bottom at y 985-986, so y 959-987.
#
# Two earlier attempts were wrong in the same way -- they started at y 940 and then y 951, and every row
# above ~959 in that column is the TEXT BOX, not the stamp. The sprite therefore carried 8-19 rows of the
# source card's text box and coloured frame edge at its top, which appeared as a red arc above the stamp and
# made the oval look misplaced. A brightness threshold cannot find the top edge, because the text box
# directly above is brighter than the stamp.
HOLO_STAMP = Region("holo_stamp", (959, 987, 341, 405), kind="ellipse", feather=1)

# The bottom strip: flat border colour, so a flat fill loses nothing. Its occluders are CONDITIONAL on the
# card -- a common has no holo stamp and a non-creature has no P/T box, and excluding a region that is not
# there leaves the template's own content standing, which showed as a black notch cut into the frame's
# bottom edge on Swamp.
BOTTOM_STRIP = Region("bottom_strip", (970, 1012, 30, 715), radius=0, feather=1)

def bottom_strip(has_pt=False, has_stamp=False):
    """The stamp is deliberately NOT an occluder: it is repainted on top after this, so painting over it
    is correct and simpler than carving a hole. The P/T box still is, since nothing repaints it later."""
    occ = [PT_BOX] if has_pt else []
    return Region(**{**BOTTOM_STRIP.__dict__, "occluders": tuple(occ)})
