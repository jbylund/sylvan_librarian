"""Affine-register cmc=0 artifact frame donors onto 30a #228, then graft the frame high band."""
import json, numpy as np, time
from PIL import Image

CUT = 485                     # 30a's measured information cutoff, in px of width
SCALES = np.arange(0.994, 1.0071, 0.003)
MAX_TRANS = 10                # px; reject wilder phase-correlation peaks
H, W = 1040, 745

def rgb(p):
    im = Image.open(p).convert("RGB")
    if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32)

def lp(a, cut=CUT):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((cut, round(cut*H/W)), Image.LANCZOS).resize((W,H), Image.LANCZOS), dtype=np.float32)

def affine(a, sx, sy):
    cx, cy = W/2, H/2
    co = (1/sx, 0, cx-cx/sx, 0, 1/sy, cy-cy/sy)
    return np.stack([np.asarray(Image.fromarray(a[...,c], mode="F")
        .transform((W,H), Image.AFFINE, co, Image.BICUBIC), dtype=np.float32) for c in range(3)], -1)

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

def fs(a, sy, sx):
    ph = np.exp(-2j*np.pi*(np.fft.fftfreq(H)[:,None]*sy + np.fft.fftfreq(W)[None,:]*sx))
    return np.stack([np.fft.ifft2(np.fft.fft2(a[...,c])*ph).real for c in range(3)], -1)

fm = np.zeros((H,W), bool)
fm[:, :44] = fm[:, 702:] = True
fm[:26, :] = fm[1014:, :] = True
for y0,y1 in ((108,136),(552,580),(628,662),(918,962)): fm[y0:y1, 44:702] = True
fm[140:950, 44:78] = fm[140:950, 668:702] = True

tgt = rgb("lotus/target_30a_228.png")
tg = lp(tgt).mean(2)
tv = tg[fm]; tv = tv-tv.mean(); tn = np.sqrt((tv**2).sum())

paths = json.load(open("lotus_frames2.json"))
t0 = time.time(); out = []; meta = []
for i, p in enumerate(paths):
    a = rgb(p); best = None
    for sx in SCALES:
        for sy in SCALES:
            d = affine(a, sx, sy)
            dy, dx = ps(tg, lp(d).mean(2))
            d = fs(d, dy, dx)
            v = lp(d).mean(2)[fm]; v = v-v.mean()
            ncc = float((v*tv).sum()/(np.sqrt((v**2).sum())*tn+1e-9))
            if best is None or ncc > best[0]: best = (ncc, sx, sy, dy, dx, d)
    out.append(best[5]); meta.append({"path":p,"ncc":best[0],"sx":best[1],"sy":best[2],"dy":best[3],"dx":best[4]})
    print(f"[{i+1}/{len(paths)}] {p.split('/')[-1][:20]:20s} NCC {best[0]:.4f} sx={best[1]:.4f} sy={best[2]:.4f}", flush=True)
np.save("aligned_donors.npy", np.stack(out))
np.save("frame_align_mask.npy", fm)
json.dump(meta, open("affine_fit.json","w"), indent=1)
print(f"done in {time.time()-t0:.0f}s")
