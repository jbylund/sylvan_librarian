"""Measure the text box's horizontal colour profile on real cards, and fit a transition to it.

Answers three things the quadratic fit in gradient_fill cannot: where the left/right transition actually
sits, how sharp it is, and how much cards differ on both. A quadratic cannot represent a sharp step at
all -- it necessarily smears one across the whole box -- so if real transitions are sharp and off-centre
the fill is wrong in both position and shape.
"""
import numpy as np
from PIL import Image, ImageFilter

BOX = (660, 950, 78, 676)
MIN_CLEAN_COL = 12      # non-ink pixels a column needs before its median is trusted

def column_background(card, box=BOX, ink_mask=None):
    """Per-column median of the NON-INK pixels: the box's background colour as a function of x."""
    y0, y1, x0, x1 = box
    s = card[y0:y1, x0:x1].astype(np.float32)
    if ink_mask is None:
        from build_templates import _ink_mask
        ink, _ = _ink_mask(s.mean(2))
        ink = np.asarray(Image.fromarray((ink*255).astype(np.uint8))
                         .filter(ImageFilter.MaxFilter(9)), dtype=np.uint8) > 128
    else:
        ink = ink_mask
    clean = ~ink
    out = np.full((s.shape[1], 3), np.nan, np.float32)
    for j in range(s.shape[1]):
        m = clean[:, j]
        if m.sum() >= MIN_CLEAN_COL:
            out[j] = np.median(s[m, j], axis=0)
    return out

def fit_tanh(prof, x0_grid=None, w_grid=None):
    """Fit c(x) = a + b*tanh((x-x0)/w) to the channel spread that carries the gradient.

    Returns (x0 fraction of box width, w in px, amplitude in levels, rms residual).
    """
    ok = ~np.isnan(prof[:, 0])
    if ok.sum() < 40: return None
    x = np.arange(prof.shape[0], dtype=np.float32)
    # use the channel combination with the largest end-to-end change (gold->blue shows in R-B)
    sig = prof[:, 0] - prof[:, 2]
    sig = np.where(ok, sig, np.nan)
    n = prof.shape[0]
    lo = np.nanmedian(sig[:max(n//6, 5)]); hi = np.nanmedian(sig[-max(n//6, 5):])
    amp = abs(hi - lo)
    x0_grid = x0_grid if x0_grid is not None else np.linspace(0.05, 0.95, 91)*n
    w_grid = w_grid if w_grid is not None else np.array([2, 4, 8, 16, 32, 64, 128, 256], np.float32)
    best = None
    xs = x[ok]; ys = sig[ok]
    for x0 in x0_grid:
        for w in w_grid:
            t = np.tanh((xs - x0)/w)
            A = np.stack([np.ones_like(t), t], -1)
            coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
            r = float(np.sqrt(np.mean((A@coef - ys)**2)))
            if best is None or r < best[0]:
                best = (r, x0/n, float(w), abs(float(coef[1]))*2)
    return dict(x0_frac=best[1], w_px=best[2], amp=best[3], rms=best[0], end_amp=amp)
