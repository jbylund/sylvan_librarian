"""Transfer the text box's low-frequency colour field from the low-res scan.

6.3% of 2015 normal-layout cards carry a watermark (guild, college, faction, set). It is a large,
smooth, low-contrast wash across the whole text box, so no bucket template can supply it -- a gold
multicolour template is correctly warm, while an Azorius-watermarked gold card reads cool and blue.

But a watermark is almost pure low frequency, which is exactly what survives downsampling. So for the
low-res-scan case it needs no asset: blur the scan hard enough to erase the rules text, blur the
template the same way, and add the difference. Structure stays with the template, colour comes from
the scan.
"""
import numpy as np
from PIL import Image, ImageFilter

BLUR = 24        # px; must be well above the text stroke pitch so glyphs vanish entirely
BOX  = (646, 966, 49, 689)
INK_CUT  = 0.40  # fraction of the background-to-ink range that counts as ink
INK_GROW = 7     # px dilation, so antialiased glyph edges are excluded too

def ink_mask(a, cut=INK_CUT, grow=INK_GROW):
    """Where the scan has text. Excluded from the lowpass -- see `transfer`."""
    v = a.mean(2)
    bg = np.percentile(v, 92); ink = np.percentile(v, 0.5)
    if bg - ink < 25:
        return np.zeros(v.shape, np.float32)
    m = (v < bg - cut*(bg - ink)).astype(np.uint8)*255
    m = np.asarray(Image.fromarray(m).filter(ImageFilter.MaxFilter(grow)), dtype=np.float32)/255.
    return m

def _blurf(a, r=BLUR):
    """Gaussian on float data, per channel. PIL cannot blur mode 'F'."""
    out = np.empty_like(a, dtype=np.float32)
    for c in range(a.shape[2]):
        lo, hi = float(a[..., c].min()), float(a[..., c].max())
        sc = 255.0/max(hi-lo, 1e-6)
        q = np.asarray(Image.fromarray(((a[..., c]-lo)*sc).astype(np.uint8))
                       .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
        out[..., c] = q/sc + lo
    return out

def _blur(a, r=BLUR):
    return np.asarray(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
                      .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)

def transfer(template, scan, box=BOX, blur=BLUR, keep=None, mask_ink=False):
    """Return `template` with the box's low-frequency colour replaced by the scan's.

    box=None applies it to the whole card. `keep` is a region left untouched (the art window, which
    already holds real pixels).
    """
    if box is None:
        box = (0, template.shape[0], 0, template.shape[1])
    y0, y1, x0, x1 = box
    out = template.astype(np.float32).copy()
    t = out[y0:y1, x0:x1]
    s = scan[y0:y1, x0:x1].astype(np.float32)
    # mask_ink applies ONLY to a text region. Never mask over the whole card: the mask catches every
    # dark frame element -- borders, bars, rules -- so the normalised convolution has almost no valid
    # samples there and the low-frequency estimate is garbage. Measured cost of getting this wrong:
    # title bar 14.28 -> 10.59, type bar 16.42 -> 11.26, outer frame 14.83 -> 8.15.
    # Normalised convolution: lowpass the scan with its OWN TEXT EXCLUDED. Blurring straight through
    # the text transfers the text's low-frequency footprint as well -- a paragraph is a large dark
    # region, so it survives any radius that still preserves a watermark. That leaked real text into
    # the template (a supposedly blank box scored ink-IoU 0.271 against the real card) and left a
    # faint dark wash under the rendered glyphs.
    w = (1.0 - ink_mask(s)) if mask_ink else np.ones(s.shape[:2], np.float32)
    w3 = w[..., None]
    num = _blurf(s*w3, blur); den = _blurf(w3, blur)
    sl = num/np.maximum(den, 1e-3)
    d = sl - _blur(t, blur)
    if keep is not None:
        ky0, ky1, kx0, kx1 = keep
        d[ky0-y0:ky1-y0, kx0-x0:kx1-x0] = 0
    out[y0:y1, x0:x1] = t + d
    return np.clip(out, 0, 255)
