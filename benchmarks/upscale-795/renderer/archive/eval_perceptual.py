import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image
from holdout import fetch, score, region_mask, REGIONS, ART, W, H
from holdout_set import bucket
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from eval_hint import degrade
from watermark import transfer
from perceptual import ssim, ink_iou, INTERIOR
TB=REGIONS["text box"]
m=region_mask(*TB)
sel=json.load(open("holdout_set.json"))
r={k:[] for k in ("p_bl","p_c","p_h","s_bl","s_c","s_h","i_bl","i_c","i_h")}
for c in sel:
    bk=bucket(c); tp=f"tmplH_{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}.npy"
    if not os.path.exists(tp): continue
    f=fetch(c)
    if not f: continue
    real=np.asarray(Image.open(f).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    bl,_,_=align_to(real,np.load(tp).astype(np.float32))
    ay0,ay1,ax0,ax1=ART; base=bl.copy(); base[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    low=degrade(real)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    b=transfer(base,low,box=None,keep=ART)
    comp=render(b,c); hint=render(b,c,hint=h)
    for tag,img in (("bl",b),("c",comp),("h",hint)):
        r["p_"+tag].append(float(score(img,real,m)[0]))
        r["s_"+tag].append(ssim(img,real,INTERIOR))
        r["i_"+tag].append(ink_iou(img,real,INTERIOR))
n=len(r["p_bl"]); md=lambda k: np.median(r[k])
print(f"text box, n={n}\n")
print(f"{'metric':16s}{'blank':>9s}{'computed':>10s}{'from scan':>11s}   who wins")
for lbl,k,hi in (("PSNR (dB)","p",True),("SSIM","s",True),("ink IoU","i",True)):
    a,b_,c_=md(k+"_bl"),md(k+"_c"),md(k+"_h")
    best=max((a,"blank"),(b_,"computed"),(c_,"from scan"))[1] if hi else None
    print(f"{lbl:16s}{a:9.3f}{b_:10.3f}{c_:11.3f}   {best}")
w=[(np.array(r["s_h"])>np.array(r["s_bl"])).sum(), (np.array(r["i_h"])>np.array(r["i_bl"])).sum()]
print(f"\nfrom-scan beats blank: SSIM {w[0]}/{n}   ink IoU {w[1]}/{n}   PSNR {int((np.array(r['p_h'])>np.array(r['p_bl'])).sum())}/{n}")
print(f"from-scan beats computed: SSIM {int((np.array(r['s_h'])>np.array(r['s_c'])).sum())}/{n}   "
      f"ink IoU {int((np.array(r['i_h'])>np.array(r['i_c'])).sum())}/{n}")
