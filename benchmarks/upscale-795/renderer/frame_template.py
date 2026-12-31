"""Build a sharp 2015-frame template by precisely aligning many high-res donors, then place it
on the 30a card using sub-pixel edge landmarks (unbiased even against a blurred edge)."""
import json, numpy as np
from PIL import Image

H, W = 1040, 745
MAX_TRANS = 8

def rgb(p):
    im = Image.open(p).convert("RGB")
    if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32)

def lp(a, cut):
    h, w = a.shape[:2]
    c = max(3, int(round(cut)))
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((c, max(3, round(c*h/w))), Image.LANCZOS).resize((w,h), Image.LANCZOS), dtype=np.float32)

def ps(g1, g2, maxs=MAX_TRANS):
    F1, F2 = np.fft.fft2(g1-g1.mean()), np.fft.fft2(g2-g2.mean())
    R = F1*np.conj(F2); R /= np.abs(R)+1e-9; r = np.fft.ifft2(R).real
    m = np.zeros_like(r, bool)
    m[:maxs+1,:maxs+1] = m[:maxs+1,-maxs:] = True
    m[-maxs:,:maxs+1] = m[-maxs:,-maxs:] = True
    pk = np.unravel_index(np.argmax(np.where(m, r, -np.inf)), r.shape)
    rf = lambda v0,vm,vp: (vm-vp)/(2*(vm-2*v0+vp)+1e-12)
    return (pk[0]-(r.shape[0] if pk[0]>r.shape[0]//2 else 0)+rf(r[pk],r[pk[0]-1,pk[1]],r[(pk[0]+1)%r.shape[0],pk[1]]),
            pk[1]-(r.shape[1] if pk[1]>r.shape[1]//2 else 0)+rf(r[pk],r[pk[0],pk[1]-1],r[pk[0],(pk[1]+1)%r.shape[1]]))

def fshift(a, sy, sx):
    ph = np.exp(-2j*np.pi*(np.fft.fftfreq(a.shape[0])[:,None]*sy + np.fft.fftfreq(a.shape[1])[None,:]*sx))
    return np.stack([np.fft.ifft2(np.fft.fft2(a[...,c])*ph).real for c in range(a.shape[2])], -1)

def edge_pos(a, ys, xs, axis):
    """Sub-pixel edge location via gradient centroid. Unbiased under symmetric blur,
    so it works against the 30a scan as well as a sharp donor."""
    if axis == "v":
        prof = a[ys, xs].mean(axis=(0,2)); origin = xs.start
    else:
        prof = a[ys, xs].mean(axis=(1,2)); origin = ys.start
    g = np.abs(np.gradient(prof))
    if g.sum() < 1e-6: return np.nan
    return origin + float((np.arange(len(g))*g).sum()/g.sum())
