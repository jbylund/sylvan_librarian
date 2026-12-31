"""Synthesise the text box interior from a colour gradient measured off the low-res scan.

The #608 approach: a card's frame is characterised by a left tint and a right tint, so a horizontal
gradient reproduces it -- including dual lands and hybrids, which get a real two-colour ramp. Applied to
the text box interior it removes both remaining donor-merge defects by construction:

  - no ghost, because no donor's text is ever averaged in;
  - no vertical striping, because the fill is smooth in x by definition. (Striping came from oracle text
    being left-aligned: lines end at different x, so the donor exclusion rate falls off to the right and
    any bias from exclusion varies with x.)

`TINT_KEEP_Q` matters: the fit must see only non-text pixels. Text darkens well under half the box, so
fitting above the 60th percentile keeps glyphs and watermarks out.
"""
import numpy as np
from PIL import Image, ImageFilter

# Bottom edge is 931, not the text box's nominal 966. Two frame elements intrude into the bottom of the
# box -- the P/T box (interior y 934-981, dark rule at 931) and the holo stamp (y 950-976) -- and the
# fill must not reach either. Neither a hard keep-out nor an additive recolour of those rectangles works:
# both leave the rectangle plainly visible as a patch. Stopping above them leaves those rows to the
# whole-card low-frequency transfer, which recolours them from the same scan while preserving their
# structure, so the two regions agree in colour and there is no seam. The rows given up carry no text --
# the last baseline sits well above 931.
BOX = (652, 931, 60, 692)
# The fit must see non-text pixels, found SPATIALLY. A global brightness percentile does not work: on a
# two-tone box it keeps only the brighter side, so the step becomes unidentifiable and every card fitted
# a single flat colour -- Mystic Gate reported identical left and right tints despite a 117-level
# gradient. Same failure as elsewhere in this project: a brightness threshold latching onto legitimate
# structure instead of the thing being measured.
INK_GROW = 9         # px dilation on the detected ink, so glyph halos are excluded too

# Two frame elements intrude into the bottom of the text box and must not be painted over. The fill's
# bottom edge is y=958, so both are clipped by it rather than missed entirely -- which is why the
# symptoms were a partly-erased stamp and a P/T box that looked semi-transparent across its top.
HOLO_STAMP = (950, 976, 330, 414)   # from bounds-2015.json; 8 rows x 84 cols inside the fill
PT_BOX     = (931, 984, 583, 694)   # measured on 13 creature cards: interior y 934-981, x 585-692,
                                    # dark rule at y=931 and y=982. 25 rows x 109 cols inside the fill.
GRAIN_R = 1.2        # px; spatial scale of synthetic parchment grain
OFFSET_FEATHER = 3   # px; fade the P/T colour offset out at the box boundary
LOWPASS_R = 24       # px; scale at which a protected region's own colour is swapped for the fit's

# The left/right transition, measured on real cards (tint_profile.py). Both are FIXED, not fitted:
# only 5 of 36 hold-out cards have any gradient at all, so per-card fitting of shape parameters is
# unidentifiable on the other 31 and just fits noise.
TINT_X0 = 0.50       # transition centre, as a fraction of box width. Measured 0.50-0.55 on every card
                     # with a real gradient, sd 0.02 -- so #608's centred transition is correct here.
TINT_W  = 32.0       # tanh half-width in px, on a 598px box: the step spans ~2W, about 11% of it.
                     # Swept: 24 -> rms 1.96, 32 -> 1.74, 48 -> 2.04.

# Per-card parameters. "lr" is 2 coefficients x 3 channels = 6 numbers: a left colour and a right
# colour, which is the whole per-card description. Nested fits of the rms error against the real card
# over non-ink pixels, on the cards that have a gradient: 1 flat colour (3 params) 20.34, left+right
# (6) 9.99, +vertical (9) 9.59, +x (12) 9.75 -- worse, a linear ramp competes with the step it is
# meant to help -- +xy (15) 9.02. So left+right captures the bulk and the rest is small change.
TERMS = "lr"

def _clean(v, grow=INK_GROW):
    """Non-text pixels of the box, from the spatial ink detector."""
    from build_templates import _ink_mask
    ink, _ = _ink_mask(v)
    ink = np.asarray(Image.fromarray((ink*255).astype(np.uint8))
                     .filter(ImageFilter.MaxFilter(grow)), dtype=np.uint8) > 128
    return ~ink

def fit_tint(scan, box=BOX, keep_q=None, x0f=TINT_X0, w=TINT_W, terms=None, keep_out=()):
    """Surface through the scan's non-text pixels: a left/right STEP plus gentle linear terms.

    A polynomial in x is the wrong basis. The real transition spans about 11% of the box width, and a
    quadratic stretched over the whole box cannot make a step that tight -- it necessarily smears it.
    Fitting the column profile on the low-res scan and scoring against the real card, rms error on the
    cards that actually have a gradient: linear 7.50, quadratic 7.40, tanh 1.74, tanh + linear 1.55.
    On flat cards all four are equivalent (~2.0), so the step costs nothing where there is no step.
    """
    y0, y1, x0, x1 = box
    s = scan[y0:y1, x0:x1].astype(np.float32)
    v = s.mean(2)
    yy, xx = np.mgrid[0:s.shape[0], 0:s.shape[1]].astype(np.float32)
    # NB: the box unpacking above rebinds x0/x1, so the centre parameter is x0f. Naming it x0
    # shadowed it with the box's left edge (60), making step a constant -1 -- collinear with the
    # ones column, so the left/right coefficient was unidentifiable and every card fitted flat.
    step = np.tanh((xx - x0f*s.shape[1])/w)
    yy /= s.shape[0]; xx /= s.shape[1]
    terms = terms or TERMS
    one = np.ones_like(xx)
    A = {"lr":     np.stack([one, step], -1),
         "lr+v":   np.stack([one, step, yy], -1),
         "full":   np.stack([one, step, xx, yy, xx*yy], -1)}[terms]
    ok = _clean(v)
    for (ky0, ky1, kx0, kx1) in keep_out:      # a stamp or P/T box is not parchment; keep it out of the fit
        ok[max(ky0-y0, 0):max(ky1-y0, 0), max(kx0-x0, 0):max(kx1-x0, 0)] = False
    out = np.empty_like(s)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A[ok], s[..., c][ok], rcond=None)
        out[..., c] = A @ coef
    return out

def grain_from(template, box=BOX, r=GRAIN_R):
    """Parchment grain lifted off the merged template: its finest scale only, which carries no glyph."""
    y0, y1, x0, x1 = box
    t = template[y0:y1, x0:x1].astype(np.float32)
    lo = np.empty_like(t)
    for c in range(3):
        lo[..., c] = np.asarray(Image.fromarray(t[..., c].clip(0, 255).astype(np.uint8))
                                .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
    return t - lo

def keep_outs(has_pt=False, has_stamp=False):
    """Regions of the box the fill must leave to the template.

    Conditional on the card, not unconditional: on a non-creature card the P/T rectangle is ordinary
    parchment, and masking it out regardless would leave a visible patch of un-recoloured template
    there.
    """
    out = []
    if has_pt: out.append(PT_BOX)
    if has_stamp: out.append(HOLO_STAMP)
    return out

# --- both regions now go through regions.py -----------------------------------------------------------
# fill() and paint_pt() are thin wrappers over regions.paint. Everything that used to be duplicated per
# region -- bounds, rounded-end masks, insets, feathering, fit-and-clamp -- lives there once. The earlier
# per-region code is what let the same four mistakes recur: wrong bounds, rectangles for lozenges, hard
# edges between differently-derived signals, and cleaning a region instead of replacing it.
import regions as R

def fill(template, scan, box=None, grain=True, terms=None, has_pt=False, has_stamp=False):
    """Paint the text box: a left/right tint fitted to the scan, plus the template's own fine grain.

    Covers the whole flat interior and lets the P/T box occlude it, rather than stopping short of both. The
    earlier version stopped at y=931 to avoid the P/T box and stamp, which left 24 rows of the merge's ghost
    standing along the bottom of every card.
    """
    reg = R.textbox(has_pt) if box is None else R.Region("textbox", box, feather=R.TEXTBOX.feather)
    g = grain_from(template, reg.bounds) if grain else None
    return R.paint(template, scan, reg, R.basis_tint, grain=g)

def paint_pt(template, scan):
    """Paint the P/T box: one colour plus vertical shading, fitted to the scan.

    Replaces the box interior rather than cleaning it. Cleaning cannot win: excluding each donor's dark
    digits biases the survivors BRIGHT, leaving a phantom digit lighter than its background. A smooth
    surface cannot represent a digit in either direction.
    """
    return R.paint(template, scan, R.PT_BOX, R.basis_shade)
