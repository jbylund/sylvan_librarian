"""Difference panel for the review sheets: where does the rebuild disagree with its own input?

A plain |ours - low| is dominated by two things that are not defects:

  - SHARPNESS. Our text is rendered from fonts, the scan is a 2.7-5x upscale, so every glyph edge differs
    even when the layout is exactly right. Blurring our render to the scan's own detail level removes this
    term, which is the same control used on the hold-out set (there, blurring closed 2.1 dB of a 6.3 dB gap).
  - INTENT. The border, bottom credit line, text box interior and set symbol are all deliberately replaced.
    They will light up, and should be read as "changed", not "wrong".

Signed rather than absolute, because the direction is the diagnostic half: the background lift that made a
light patch beside 30a's wordmark reads as an unmistakable red blob, where an absolute map would only say
"disagreement". Red = ours is brighter, blue = ours is darker, neutral grey = agreement.
"""
import numpy as np
from PIL import Image, ImageFilter

SCALE   = 40.0   # levels mapped to full saturation; clipped past this so one bad region cannot flatten the rest
SIG_MAX = 4.0
SIG_STEP = 0.25
DETAIL_R = 1.5   # px; radius the detail metric measures at

def _detail(g, r=DETAIL_R):
    lo = np.asarray(Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))
                    .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
    return float(np.std(g - lo))

def _blur(img, s):
    if s <= 0: return img
    return np.stack([np.asarray(Image.fromarray(np.clip(img[..., c], 0, 255).astype(np.uint8))
                                .filter(ImageFilter.GaussianBlur(float(s))), dtype=np.float32)
                     for c in range(3)], -1)

def match_sigma(built, low, box=None):
    """Blur radius that brings our render to the scan's detail level, so the map is not just 'we are sharper'."""
    if box is not None:
        y0, y1, x0, x1 = box; built = built[y0:y1, x0:x1]; low = low[y0:y1, x0:x1]
    target = _detail(low.mean(2))
    best = (0.0, abs(_detail(built.mean(2)) - target))
    s = SIG_STEP
    while s <= SIG_MAX:
        e = abs(_detail(_blur(built, s).mean(2)) - target)
        if e < best[1]: best = (s, e)
        s += SIG_STEP
    return best[0]

def panel(built, low, scale=SCALE, sigma=None):
    """Signed, sharpness-matched difference as an RGB image. Returns (rgb, sigma, rms)."""
    sigma = match_sigma(built, low) if sigma is None else sigma
    d = _blur(built, sigma).mean(2) - low.mean(2)
    t = np.clip(d/scale, -1.0, 1.0)
    base = 235.0
    out = np.empty(d.shape + (3,), dtype=np.float32)
    pos = np.clip(t, 0, 1); neg = np.clip(-t, 0, 1)
    out[..., 0] = base - neg*base*0.85          # ours darker -> blue
    out[..., 1] = base - (pos + neg)*base*0.85
    out[..., 2] = base - pos*base*0.85          # ours brighter -> red
    return out, sigma, float(np.sqrt((d**2).mean()))
