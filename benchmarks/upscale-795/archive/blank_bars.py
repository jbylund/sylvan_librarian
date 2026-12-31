"""Rebuild a card bar (title / type) text-free: no name, mana cost, type line or set symbol.

The bar is a horizontally symmetric rounded rect whose interior varies mostly vertically, and whose
left end is text-free (glyphs start well inside). So:
  * the plateau comes from a ghost-free middle band, per row;
  * both caps come from the real left cap, the right one mirrored about the bar's centre axis as a
    2D block, which reproduces the cap curve exactly instead of stepping between rows.
"""
import numpy as np

OUTSET    = 8    # px to start left of the nominal bar edge, so the cap curve is inside
BLEND     = 8    # px cosine blend between cap and plateau
TRACE_PAD = 14

def _trace(g, y0, y1, xa, xb, pad=TRACE_PAD):
    L = np.zeros(y1-y0); R = np.zeros(y1-y0)
    for i, y in enumerate(range(y0, y1)):
        row = g[y]
        L[i] = xa-pad + np.argmax(np.abs(np.gradient(row[xa-pad:xa+pad])))
        R[i] = xb-pad + np.argmax(np.abs(np.gradient(row[xb-pad:xb+pad])))
    return L, R

def bar_centre(img, y0, y1, xa, xb):
    """Sub-pixel horizontal centre of the bar, from its traced outline."""
    L, R = _trace(img.mean(2), y0, y1, xa, xb)
    return float(np.median((L+R)/2.0))

def rebuild_bar(img, y0, y1, xa, xb, clean_x, text_start):
    out = img.copy().astype(np.float32)
    cx = bar_centre(img, y0, y1, xa, xb)
    plateau = img[y0:y1, clean_x[0]:clean_x[1]].mean(1)            # (rows, 3)
    x0 = int(np.floor(cx - (xb-xa)/2)) - OUTSET                     # just outside the left cap
    x1 = int(np.ceil(cx + (xb-xa)/2)) + OUTSET
    CAP_W = text_start - x0 - 2                                     # stop short of the glyphs
    span = np.arange(x0, x1+1)
    # plateau everywhere inside, then lay the real cap over both ends
    block = np.repeat(plateau[:, None, :], len(span), axis=1)
    cap = img[y0:y1, x0:x0+CAP_W].astype(np.float32)
    block[:, :CAP_W] = cap
    # mirror the left cap about cx: output column x samples input column 2*cx - x
    src = 2*cx - span[-CAP_W:]
    lo = np.floor(src).astype(int); frac = (src-lo)[None, :, None]
    block[:, -CAP_W:] = img[y0:y1, lo]*(1-frac) + img[y0:y1, lo+1]*frac
    w = 0.5 - 0.5*np.cos(np.pi*np.clip(np.arange(BLEND)/BLEND, 0, 1))
    for j, ww in enumerate(w):                                     # soften both junctions
        block[:, CAP_W+j]        = block[:, CAP_W-1]*(1-ww) + plateau*ww
        block[:, -CAP_W-1-j]     = block[:, -CAP_W]*(1-ww)  + plateau*ww
    out[y0:y1, x0:x1+1] = block
    return out, cx
