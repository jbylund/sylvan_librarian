"""Composite a holo stamp lifted from a single high-res scan.

The stamp is identical on every stamped card, so one sprite serves all of them -- and it is sharper than the
donor merge, which smears it: measured detail 12.00 on a 40-donor merged template against 27.18 on the
sharpest single high-res scan, 2.27x.

That also removes it from the list of things earlier passes had to avoid painting over. It is drawn LAST,
so nothing can clip it; previous attempts kept the merge's stamp and repeatedly cut its lower half off.
"""
import os
import numpy as np
import regions as R

SP = os.path.dirname(os.path.abspath(__file__))
SPRITE = os.path.join(SP, "holo_sprite.npy")
ALPHA  = os.path.join(SP, "holo_alpha.npy")
EDGE_FEATHER = 1.0     # px; the ellipse edge is antialiased on the real card
SEARCH = 14            # px; how far to search when registering the sprite to the scan's own stamp

_cache = {}

def sprite():
    if "s" not in _cache:
        s = np.load(SPRITE).astype(np.float32)
        a = np.load(ALPHA).astype(np.float32)
        _cache["s"] = (s, a)
    return _cache["s"]

def _register(scan, spr, al, y0, x0, search=SEARCH):
    """Offset that best lines the sprite up with the scan's own stamp.

    Located by MATCHING, not by thresholding. A fixed brightness threshold cannot find it: the text box
    directly above the stamp is bright too, so every window-based attempt saturated on its own edges and
    returned the window rather than the stamp. Matching a masked patch has no such failure mode.
    """
    h, w = spr.shape[:2]
    ref = (spr.mean(2) - spr.mean(2)[al > 0.5].mean())*(al > 0.5)
    best = None
    for ddy in range(-search, search+1):
        for ddx in range(-search, search+1):
            yy, xx = y0+ddy, x0+ddx
            if yy < 0 or xx < 0 or yy+h > scan.shape[0] or xx+w > scan.shape[1]:
                continue
            win = scan[yy:yy+h, xx:xx+w].mean(2)
            win = (win - win[al > 0.5].mean())*(al > 0.5)
            score = float((ref*win).sum())
            if best is None or score > best[0]:
                best = (score, ddy, ddx)
    return (best[1], best[2]) if best else (0, 0)

def paint(card_img, scan=None, region=R.HOLO_STAMP):
    """Draw the stamp over whatever is beneath it, recoloured to the scan's own stamp.

    The stamp's DESIGN is identical on every card but its holographic colour is not: measured across eight
    high-res scans the same stamp reads silvery on dsk/mkc/m3c, cyan on m19/plst and cream on mid. So the
    sprite supplies structure and the target's own scan supplies colour -- the same split used for the text
    box and the P/T box. Without it a cyan-cast sprite would be pasted onto every card.
    """
    if not os.path.exists(SPRITE):
        return card_img
    s, a = sprite()
    y0, y1, x0, x1 = region.bounds
    h, w = min(s.shape[0], y1-y0), min(s.shape[1], x1-x0)
    s = s[:h, :w].copy(); al = a[:h, :w]
    dy = dx = 0
    if scan is not None and al.any():
        dy, dx = _register(scan, s, al, y0, x0)
        y0 += dy; x0 += dx
        want = np.median(scan[y0:y0+h, x0:x0+w][al > 0.5], axis=0)
        have = np.median(s[al > 0.5], axis=0)
        s = np.clip(s + (want - have), 0, 255)
    out = card_img.astype(np.float32).copy()
    a3 = al[..., None]
    out[y0:y0+h, x0:x0+w] = out[y0:y0+h, x0:x0+w]*(1-a3) + s*a3
    return out


# --- matte-based stamp, stacked over many donors ------------------------------------------------------------
# The single-scan sprite above is sharp but wrong in extent: its region is 28x64 px, and stacking 40 high-res
# stamped donors and solving an alpha matte the way `set_symbol` does puts the real stamp at 55x80 -- which is
# why it composited undersized and offset. The matte also covers the oval AND its dark surround as one unit,
# so the black margin travels with the stamp instead of being left to whatever painted the bottom of the box.
#
# Extraction is only reliable for one era so far. Stacking by release date:
#     2015-2019  coverage 0.359, fragmentary
#     2020-2022  coverage 0.454, clean and complete   <- 30a released 2022-11-28 falls here
#     2023-2025  coverage 0.146, mostly empty
# Matte IoU is 0.680 between the first two and 0.31-0.37 against the third, so the design does change, but the
# two poor bins are extraction failures rather than established differences -- the regression needs background
# variation and those pools give it less. So cards outside the good bin keep the single-scan path until their
# matte is trustworthy, rather than being given a sprite known to be broken.
STAMP_WIN  = (936, 1002, 310, 440)
MATTE_ERAS = (("2020-01-01", "2023-01-01", "stamp_2020-2022.npy"),)

def matte_for(card):
    """(symbol, alpha, window) from the stacked matte if this card's era has a good one, else None."""
    d = (card.get("released_at") or "")
    for lo, hi, f in MATTE_ERAS:
        if lo <= d < hi:
            p = os.path.join(SP, f)
            if os.path.exists(p):
                a = np.load(p).astype(np.float32)
                return a[..., :3], a[..., 3], STAMP_WIN
    return None

def paint_matte(card_img, card):
    """Composite the stacked stamp through its matte. Returns None if this era has no usable matte."""
    m = matte_for(card)
    if m is None: return None
    sym, al, (y0, y1, x0, x1) = m
    out = card_img.astype(np.float32).copy()
    a = np.clip(al, 0, 1)[..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1]*(1-a) + sym*a
    return out
