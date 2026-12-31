"""Reconstruct a card's set symbol, the one frame element the donor merge necessarily destroys.

Every donor in a bucket comes from a different set, so the de-ghosting median resolves the symbol area to
plain background: our renders emit a blank where every real card carries a mark. It cannot be fixed inside the
merge, because the symbol is a property of (set, rarity), not of the bucket.

The symbol is CONSTANT across every card sharing a set and rarity -- unlike artwork -- so many scans are
samples of one signal. Two consequences, and it is worth being precise about which is real:

  - Stacking DENOISES. With 113 30a rares the noise falls by sqrt(113) ~ 10x.
  - Stacking does NOT super-resolve. Measured sub-pixel offsets across 40 30a rares are sd 0.02 px, i.e.
    every scan sits on the identical pixel grid, so there is no sub-pixel diversity to exploit and the blur
    is common to all samples. Shift-and-add on a finer grid would return the same blurred image.

So resolution has to come from somewhere else: a set that has BOTH low-res and high-res printings of the same
symbol lets the blur kernel be measured directly (`ltr` has 128 low-res and 145 high-res rares). The kernel
learned there deblurs the stack for a set that has only low-res printings, which is 30a's whole problem.

The alpha matte comes free from the same stack. The symbol sits on the type bar, whose colour varies per card,
so compositing needs a real matte rather than a paste. Across donors the observed pixel is
`v_i = alpha*symbol + (1-alpha)*bg_i`, and bg_i genuinely varies (sd 18 levels over 30a rares), so
regressing v against bg per pixel gives slope 1-alpha and intercept alpha*symbol -- a matte and a colour,
solved from the background diversity we already have.
"""
import os
import numpy as np
from PIL import Image, ImageFilter

# Generous window around the 2015 frame's symbol, at the right end of the type line. Wide enough for 30a,
# whose "symbol" is a two-line "30TH EDITION" wordmark rather than a compact glyph.
WIN = (586, 654, 570, 700)
# Bar background is sampled to the LEFT of the symbol on the same rows -- same lighting, same frame element,
# and guaranteed free of the symbol itself.
BG_X = (450, 556)
MIN_DONORS = 8        # below this the per-pixel regression is too noisy to trust
BG_SD_MIN  = 4.0       # levels; the matte regression needs the background to actually vary

def window(img, win=WIN):
    y0, y1, x0, x1 = win
    return img[y0:y1, x0:x1].astype(np.float32)

def bar_level(img, win=WIN, bg_x=BG_X):
    y0, y1, _, _ = win
    return float(img[y0:y1, bg_x[0]:bg_x[1]].mean())

def stack(imgs, levels):
    """Mean stack plus a per-pixel alpha matte and symbol colour, from background variation across donors.

    Returns (symbol_rgb, alpha, mean_stack). Where alpha is ~0 the pixel is bar, not symbol.
    """
    V = np.stack(imgs, 0)                      # n, h, w, 3
    b = np.asarray(levels, dtype=np.float32)
    mean = V.mean(0)
    if len(imgs) < MIN_DONORS or b.std() < BG_SD_MIN:
        # not enough background diversity to separate matte from colour; fall back to a contrast matte
        return mean, _contrast_alpha(mean, float(b.mean())), mean
    bc = b - b.mean()
    denom = float((bc**2).sum())
    sym = np.empty_like(mean); alpha = np.zeros(mean.shape[:2], dtype=np.float32)
    # v = a + s*bg  ->  s = 1-alpha,  a = alpha*symbol
    s = np.einsum("n,nhwc->hwc", bc, V - mean) / denom
    a = mean - s*b.mean()
    al = np.clip(1.0 - s.mean(2), 0.0, 1.0)
    alpha = al
    # Colour from a/alpha is unstable where alpha is small -- the division amplifies per-channel regression
    # noise into visible fringing (a red cast on 30a's "30"). Where the matte is opaque the background
    # contributes almost nothing, so the mean stack IS the symbol colour and needs no division. Blend to the
    # solved colour only in the partial-coverage band, and only above OPAQUE_MIN.
    OPAQUE = 0.75
    with np.errstate(divide="ignore", invalid="ignore"):
        solved = a/np.maximum(alpha[..., None], 1e-3)
    w = np.clip((alpha[..., None] - 0.05)/(OPAQUE - 0.05), 0, 1)   # 0 at the matte edge, 1 where opaque
    sym = np.where(alpha[..., None] > OPAQUE, mean, w*mean + (1-w)*solved)
    return np.clip(sym, 0, 255), alpha, mean

def _contrast_alpha(mean, bg):
    """Matte from contrast against a known bar level, for when regression is unavailable."""
    d = np.abs(mean.mean(2) - bg)
    return np.clip(d/max(d.max(), 1e-6), 0, 1).astype(np.float32)

def learn_kernel(low, high, k=9, reg=2e-2):
    """Least-squares blur kernel mapping a high-res stack onto a low-res stack of the SAME symbol.

    Solved on the greyscale stacks: build the matrix of shifted copies of `high` and fit the kernel that best
    reproduces `low`. Ridge term keeps it from fitting noise into a spiky kernel.
    """
    H = high.mean(2) if high.ndim == 3 else high
    L = low.mean(2) if low.ndim == 3 else low
    H = H - H.mean(); L = L - L.mean()
    r = k//2
    cols = []
    for dy in range(-r, r+1):
        for dx in range(-r, r+1):
            cols.append(np.roll(np.roll(H, dy, 0), dx, 1).ravel())
    A = np.stack(cols, 1)
    ATA = A.T @ A + reg*np.eye(A.shape[1])*float(np.trace(A.T @ A))/A.shape[1]
    w = np.linalg.solve(ATA, A.T @ L.ravel())
    return w.reshape(k, k)

def deconvolve(img, psf, snr=90.0):
    """Wiener deconvolution of a stacked (hence near noise-free) symbol by a measured PSF."""
    h, w = img.shape[:2]
    P = np.zeros((h, w), dtype=np.float32)
    k = psf.shape[0]; r = k//2
    P[:k, :k] = psf
    P = np.roll(np.roll(P, -r, 0), -r, 1)
    F = np.fft.fft2(P)
    G = np.conj(F)/(np.abs(F)**2 + 1.0/snr)
    out = np.empty_like(img)
    ch = img if img.ndim == 3 else img[..., None]
    for c in range(ch.shape[2]):
        out[..., c] = np.real(np.fft.ifft2(np.fft.fft2(ch[..., c])*G))
    return np.clip(out, 0, 255)

# Cleanup of the raw matte. The regression answers "does this pixel track the bar level", which is true of
# the symbol but ALSO of other frame structure inside the window: the bar's bottom edge, the frame's right
# curve, and any type-line text that reaches in. Measured on ltr commons, deconvolving the matte gains only
# 12% MSE and adds visible ringing, so the sharpening step was dropped -- the stacked low-res silhouette is
# already as sharp as the high-res one (alpha detail 51.00 vs 51.07). Isolating the symbol is what pays.
# The regression leaves a low but non-zero alpha across the bar background -- 38-42% of the window sat
# between 0.05 and 0.5 on the 30a sprites. Compositing the stack's mean colour there is invisible on a light
# bar and obvious on a dark one, which is exactly where it was spotted: a light patch up and left of 30a's
# wordmark on black cards. Flooring alpha and re-ramping removes it while keeping the symbol's antialiased
# edge, which legitimately IS partial.
# A threshold alone cannot fix this. The regression's background alpha reaches 0.5, so any global floor
# leaves a residue, and alpha as low as 0.05 still lifts a dark bar by ~8 levels because the stack's colour is
# ~200 against a bar at ~45. So gate on STRUCTURE: the symbol is compact, so keep a dilated core of confident
# pixels and force everything outside it to exactly zero. Measured on a synthetic dark bar, this takes the
# worst background lift from +9.8 levels to ~0 while keeping the antialiased edge inside the dilation.
# A plain high threshold plus dilation cut too much: at floor 0.35 and core 0.60 the effective raw cut is
# 0.74, which drops a wordmark's thin strokes -- "30TH" lost its "TH" and Shadow of the Enemy lost its
# triangle. Hysteresis instead, as the ink de-ghosting elsewhere in this work already does: seed on pixels
# that are confidently symbol, then grow only into CONNECTED pixels above a much lower bar. A thin stroke
# attached to a solid glyph survives; isolated background noise, which is what caused the light spot, does not.
SEED_Q  = 0.55       # raw alpha for a confident seed
GROW_Q  = 0.18       # raw alpha a pixel needs to be admitted, if connected to a seed
GROW_IT = 14         # dilation steps; bounds how far a stroke can reach from its seed
DESPECKLE = 3      # px median, to kill isolated regression noise
EDGE_DROP  = 4     # rows/cols discarded at the window edges, where the frame's own structure lives
BOX_Q      = 0.55  # alpha level that counts as "symbol" when finding the bounding box
BOX_PAD    = 2

def clean_alpha(alpha, despeckle=DESPECKLE, edge=EDGE_DROP, q=BOX_Q, pad=BOX_PAD):
    """Despeckle, drop the window's own frame structure, then keep only the symbol's bounding box.

    A bounding box rather than a connected component: 30a's "symbol" is a two-line "30TH EDITION" wordmark,
    which is a dozen disconnected glyphs, so a largest-component rule would keep one letter.
    """
    a = np.asarray(Image.fromarray((np.clip(alpha, 0, 1)*255).astype(np.uint8))
                   .filter(ImageFilter.MedianFilter(despeckle)), dtype=np.float32)/255.
    a[:edge, :] = 0; a[-edge:, :] = 0; a[:, :edge] = 0; a[:, -edge:] = 0
    ok = a > GROW_Q
    keep = a > SEED_Q
    for _ in range(GROW_IT):
        grown = np.asarray(Image.fromarray((keep*255).astype(np.uint8))
                           .filter(ImageFilter.MaxFilter(3)), dtype=np.uint8) > 128
        nxt = grown & ok
        if nxt.sum() == keep.sum(): break
        keep = nxt
    a = a*keep
    m = a > q
    if not m.any():
        return np.zeros_like(a)
    ys, xs = np.where(m)
    y0 = max(ys.min()-pad, 0); y1 = min(ys.max()+1+pad, a.shape[0])
    x0 = max(xs.min()-pad, 0); x1 = min(xs.max()+1+pad, a.shape[1])
    out = np.zeros_like(a); out[y0:y1, x0:x1] = a[y0:y1, x0:x1]
    return out

def build(imgs, win=WIN):
    """Symbol colour + cleaned matte for one (set, rarity), from any number of donor scans."""
    W = [window(i, win) for i in imgs]
    B = [bar_level(i, win) for i in imgs]
    sym, alpha, mean = stack(W, B)
    return sym, clean_alpha(alpha), mean

def paint(base, sym, alpha, win=WIN, gain=1.0):
    """Composite the symbol onto a card through its matte, leaving the bar itself untouched."""
    y0, y1, x0, x1 = win
    out = base.astype(np.float32).copy()
    a = (np.clip(alpha, 0, 1)*gain)[..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1]*(1-a) + sym*a
    return out


# --- per-(set, rarity) sprite cache -------------------------------------------------------------------------
# The symbol is a property of (set, rarity) and nothing else, so one sprite serves every card sharing those.
# Cached on disk because building one costs a stack of donor fetches.
SPRITE_DIR = "symcache"
DONOR_LIM  = 30    # donors per sprite. sqrt(30) ~ 5.5x noise reduction, which is most of the benefit: going
                   # to 113 on 30a rares changed the stack's detail by under 2%. Keeps a cold sprite cheap.

_CARDS = None

def _all_cards():
    global _CARDS
    if _CARDS is None:
        import json
        _CARDS = json.load(open("default-cards.json"))
    return _CARDS

def _donor_scans(st, rar, border, lim=DONOR_LIM):
    from rebuild_a30 import scan          # imported lazily: rebuild_a30 imports this module
    out = []
    for c in _all_cards():
        if c.get("set") != st or c.get("frame") != "2015": continue
        if rar is not None and c.get("rarity") != rar: continue
        if c.get("digital") or c.get("frame_effects"): continue
        # border_color is part of the key, not an afterthought: a BORDERLESS printing has no type bar in this
        # window at all, so mixing it in averages two incompatible layouts. `ltr` mythic is 12/18 borderless,
        # which is why Shadow of the Enemy's symbol came out as noise -- and frame_effects is empty on those,
        # so filtering effects alone did not catch it.
        if c.get("border_color") != border: continue
        if c.get("full_art") or c.get("textless"): continue
        try: out.append(scan(c))
        except Exception: pass
        if len(out) >= lim: break
    return out

def sprite_for(card, win=WIN):
    """(symbol, alpha) for this card's set and rarity, or None when there are too few donors.

    Prefers nothing in particular about resolution: a set with high-res printings gets a sharper stack for
    free, and a set with only low-res printings -- 30a, the whole point -- still gets a usable one, because
    the matte's silhouette survives the blur.
    """
    st, rar = card.get("set"), card.get("rarity")
    bd = card.get("border_color") or "black"
    if not st or not rar: return None
    if bd != "black": return None          # only the normal bordered layout has a symbol in this window
    os.makedirs(SPRITE_DIR, exist_ok=True)
    p = f"{SPRITE_DIR}/{st}_{rar}_{bd}.npy"
    if os.path.exists(p):
        a = np.load(p)
        return (a[..., :3], a[..., 3]) if a.shape[-1] == 4 else None
    ims = _donor_scans(st, rar, bd)
    if len(ims) >= MIN_DONORS:
        sym, alpha, _ = build(ims, win)
    else:
        # A rarity can be too thin on its own -- `ltr` mythic has under 8 black-bordered plain-frame
        # printings once borderless is excluded, which left Shadow of the Enemy blank. But a set symbol's
        # SHAPE is the same at every rarity; rarity is carried by the fill colour (black/silver/gold/red).
        # So pool every rarity for the matte, and take the colour from the few same-rarity donors, whose mean
        # is reliable exactly where the matte is opaque because the bar contributes nothing there.
        pool = _donor_scans(st, None, bd, lim=DONOR_LIM*2)
        if len(pool) < MIN_DONORS:
            np.save(p, np.zeros((1, 1, 1), dtype=np.float32))   # negative cache, so we do not refetch
            return None
        _, alpha, _ = build(pool, win)
        if ims:
            sym = np.stack([window(i, win) for i in ims]).mean(0)
        else:
            sym = np.stack([window(i, win) for i in pool]).mean(0)
    np.save(p, np.dstack([sym, alpha[..., None]]).astype(np.float32))
    return sym, alpha
