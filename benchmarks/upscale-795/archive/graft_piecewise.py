"""Piecewise frame graft: register donors locally per bevel band, then transfer the high band."""
import json, numpy as np
from PIL import Image

CUT = 485          # 30a information cutoff, px of width
HB_TOL = 5.0       # levels; donor high-band agreement required to graft a pixel
MIN_NCC = 0.80     # reject a donor for a band if it will not align there
MAX_TRANS = 6      # px
FEATHER = 4        # px, cosine blend at band edges so grafts do not show seams
H, W = 1040, 745

def rgb(p):
    im = Image.open(p).convert("RGB")
    if im.size != (W,H): im = im.resize((W,H), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32)
def lp(a, cut=CUT):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((cut, round(cut*H/W)), Image.LANCZOS).resize((W,H), Image.LANCZOS), dtype=np.float32)
def ps(g1, g2, maxs=MAX_TRANS):
    F1,F2 = np.fft.fft2(g1-g1.mean()), np.fft.fft2(g2-g2.mean())
    R = F1*np.conj(F2); R /= np.abs(R)+1e-9; r = np.fft.ifft2(R).real
    m = np.zeros_like(r, bool)
    m[:maxs+1,:maxs+1] = m[:maxs+1,-maxs:] = True
    m[-maxs:,:maxs+1] = m[-maxs:,-maxs:] = True
    pk = np.unravel_index(np.argmax(np.where(m,r,-np.inf)), r.shape)
    rf = lambda v0,vm,vp: (vm-vp)/(2*(vm-2*v0+vp)+1e-12)
    return (pk[0]-(r.shape[0] if pk[0]>r.shape[0]//2 else 0)+rf(r[pk],r[pk[0]-1,pk[1]],r[(pk[0]+1)%r.shape[0],pk[1]]),
            pk[1]-(r.shape[1] if pk[1]>r.shape[1]//2 else 0)+rf(r[pk],r[pk[0],pk[1]-1],r[pk[0],(pk[1]+1)%r.shape[1]]))
def fshift(a, sy, sx):
    ph = np.exp(-2j*np.pi*(np.fft.fftfreq(a.shape[0])[:,None]*sy + np.fft.fftfreq(a.shape[1])[None,:]*sx))
    return np.stack([np.fft.ifft2(np.fft.fft2(a[...,c])*ph).real for c in range(a.shape[2])], -1)

# bands we graft: frame structure only, no art and no glyphs. (y0,y1,x0,x1)
BANDS = {
 "art box top":      (104,142,  36,710),
 "art box bottom":   (548,584,  36,710),
 "art box left":     (104,584,  36, 80),
 "art box right":    (104,584, 666,710),
 "type bar top":     (572,600,  36,710),
 "textbox top":      (624,668,  36,710),
 "textbox bottom":   (914,968,  36,710),
 "textbox left":     (624,968,  36, 82),
 "textbox right":    (624,968, 662,710),
 "border left":      ( 20,1020,  6, 44),
 "border right":     ( 20,1020,702,740),
 "border top":       (  4, 30,  20,726),
 "border bottom":    (1010,1036, 20,726),
}

tgt = rgb("lotus/target_30a_228.png")
tlp = lp(tgt)
donors = [rgb(p) for p in json.load(open("lotus_frames2.json"))]
dlp = [lp(d) for d in donors]
dhb = [d - l for d,l in zip(donors, dlp)]

out = tgt.copy()
weight = np.zeros((H,W), dtype=np.float32)
report = []
for nm,(y0,y1,x0,x1) in BANDS.items():
    R = (slice(y0,y1), slice(x0,x1))
    ref = tlp[R].mean(2); rv = ref-ref.mean(); rn = np.sqrt((rv**2).sum())
    hbs = []; nccs = []
    for d_lp, d_hb in zip(dlp, dhb):
        dy,dx = ps(ref, d_lp[R].mean(2))
        shifted_lp = fshift(d_lp[R], dy, dx)
        v = shifted_lp.mean(2); v = v-v.mean()
        ncc = float((v*rv).sum()/(np.sqrt((v**2).sum())*rn+1e-9))
        if ncc < MIN_NCC: continue
        hbs.append(fshift(d_hb[R], dy, dx)); nccs.append(ncc)
    if len(hbs) < 3:
        report.append((nm, len(hbs), 0.0, 0.0)); continue
    st = np.stack(hbs); med = np.median(st, 0)
    inv = np.abs(st-med).mean(3).max(0) < HB_TOL
    # feather so band edges do not seam
    hh, ww = inv.shape
    fy = np.clip(np.minimum(np.arange(hh), hh-1-np.arange(hh))/FEATHER, 0, 1)
    fx = np.clip(np.minimum(np.arange(ww), ww-1-np.arange(ww))/FEATHER, 0, 1)
    w = inv.astype(np.float32) * np.outer(0.5-0.5*np.cos(np.pi*fy), 0.5-0.5*np.cos(np.pi*fx))
    prev = weight[R]
    keep = w > prev
    upd = np.where(keep, w, prev)
    out[R] = np.where(keep[...,None], tgt[R]+med*w[...,None], out[R])
    weight[R] = upd
    report.append((nm, len(hbs), float(np.mean(nccs)), inv.mean()*100))

print(f"{'band':18s}{'donors':>8s}{'mean NCC':>10s}{'grafted':>10s}")
for nm,n,ncc,pct in report:
    print(f"{nm:18s}{n:8d}{ncc:10.3f}{pct:9.1f}%")
np.save("piecewise_frame.npy", np.clip(out,0,255))
np.save("piecewise_weight.npy", weight)
print(f"\ntotal card area grafted: {(weight>0).mean()*100:.1f}%")
