"""Perceptual scores for the hold-out test, alongside PSNR.

PSNR is the wrong yardstick for a text region. A blank text box contains no rules text at all -- plainly
wrong to a human -- yet it beats a good render by ~2 dB, because squared error punishes a glyph a few px
out of place more than it rewards the glyph being there. Structure-based scores do not have that
inversion: they ask whether the local pattern matches, not whether pixels line up exactly.

SSIM here is a self-contained implementation (no skimage/scipy in this env): an 11x11 Gaussian-weighted
local mean/variance/covariance, which is the standard formulation.
"""
import numpy as np
from PIL import Image, ImageFilter

# Perceptual scores must be taken on the box INTERIOR, never the region used for PSNR: that includes
# the box's dark bevel, and a relative ink threshold latches onto it instead of the text. With the
# bevel in frame an empty template scored ink-IoU 0.242 -- the bevel matching itself. This same trap
# (a relative threshold finding frame structure) has now appeared in the name calibration, the P/T
# search, the line extents, the art strip and here.
INTERIOR = (660, 950, 78, 676)

C1 = (0.01*255)**2
C2 = (0.03*255)**2
SSIM_SIGMA = 1.5      # px; the standard 11x11 Gaussian window

SSIM_WIN = 11         # taps; the standard SSIM window

def _kernel(sigma=SSIM_SIGMA, n=SSIM_WIN):
    x = np.arange(n, dtype=np.float32) - (n-1)/2
    k = np.exp(-(x*x)/(2*sigma*sigma))
    return k/k.sum()

_K = _kernel()

def _g(a):
    """Separable Gaussian on float data. PIL cannot blur mode 'F', and SSIM needs float precision, so
    do it directly: pad by reflection and accumulate the 11 taps along each axis."""
    a = a.astype(np.float32)
    r = (len(_K)-1)//2
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(2)], mode="reflect")
        out = np.zeros_like(a)
        for i, w in enumerate(_K):
            sl = [slice(None)]*2
            sl[ax] = slice(i, i + a.shape[ax])
            out += w*p[tuple(sl)]
        a = out
    return a

def ssim(a, b, region=None):
    """Mean SSIM over `region` (y0,y1,x0,x1), on luma."""
    if region is not None:
        y0, y1, x0, x1 = region
        a = a[y0:y1, x0:x1]; b = b[y0:y1, x0:x1]
    a = a.mean(2).astype(np.float32); b = b.mean(2).astype(np.float32)
    ma, mb = _g(a), _g(b)
    saa = _g(a*a) - ma*ma; sbb = _g(b*b) - mb*mb; sab = _g(a*b) - ma*mb
    s = ((2*ma*mb + C1)*(2*sab + C2)) / ((ma*ma + mb*mb + C1)*(saa + sbb + C2))
    return float(s.mean())

def ink_iou(a, b, region=None, cut=0.45):
    """Overlap of the ink masks -- does text sit where the real card's text sits?

    Directly perceptual for this problem, and it cannot be gamed by drawing nothing: a blank box scores
    0 by construction, where PSNR rewards it.
    """
    if region is not None:
        y0, y1, x0, x1 = region
        a = a[y0:y1, x0:x1]; b = b[y0:y1, x0:x1]
    def mask(v):
        v = v.mean(2)
        bg = np.percentile(v, 92); ink = np.percentile(v, 0.5)
        if bg - ink < 25: return np.zeros(v.shape, bool)
        return v < bg - cut*(bg - ink)
    ma, mb = mask(a), mask(b)
    u = (ma | mb).sum()
    return float((ma & mb).sum()/u) if u else 1.0
