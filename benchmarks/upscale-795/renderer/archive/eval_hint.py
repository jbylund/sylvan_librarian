"""Score computed typesetting against layout read off the card's own low-res scan.

The hint is read from the card degraded to the 30a band (485px wide), which is the situation we
actually care about: a low-res scan exists and we want a high-res rebuild of it.
"""
import sys, os, json, collections, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image
from holdout import fetch, score, region_mask, REGIONS, ART, W, H
from holdout_set import bucket, shape
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from watermark import transfer
import gradient_fill as G

LOWRES_W = 485      # the 30a band: 745px card downsampled to this and back

def degrade(a):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((LOWRES_W, round(LOWRES_W*H/W)), Image.LANCZOS)
        .resize((W,H), Image.LANCZOS), dtype=np.float32)

sel=json.load(open("holdout_set.json"))
rows=[]; missing=collections.Counter()
for c in sel:
    bk=bucket(c); slug=f"{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}"
    tp=f"tmplH_{slug}.npy"
    if not os.path.exists(tp): missing[slug]+=1; continue
    f=fetch(c)
    if not f: missing["cdn:"+c["set"]]+=1; continue
    real=np.asarray(Image.open(f).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    blank=np.load(tp).astype(np.float32)
    bl,_,_=align_to(real,blank)
    ay0,ay1,ax0,ax1=ART
    base=bl.copy(); base[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    low=degrade(real)
    hint=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    a=render(base,c)
    bs=G.fill(transfer(base,low,box=None,keep=ART), low)
    if bk[4]=="pt": bs=G.paint_pt(bs, low)
    b=render(bs,c,hint=hint)
    rec={"name":c["name"],"shape":shape(c),"hint_n":(hint or {}).get("n"),"hint_size":(hint or {}).get("size")}
    for lbl,(y0,y1,x0,x1) in REGIONS.items():
        m=region_mask(y0,y1,x0,x1)
        rec[lbl]=(float(score(base,real,m)[0]),float(score(a,real,m)[0]),float(score(b,real,m)[0]))
    rows.append(rec)
    np.save(f"hint_{c['set']}_{c['collector_number']}.npy",b)
    d=rec["text box"]
    print(f"  {c['name'][:24]:26s} text: blank {d[0]:5.2f}  computed {d[1]:5.2f}  hint {d[2]:5.2f}  "
          f"{d[2]-d[1]:+5.2f}", flush=True)
print(f"\nscored {len(rows)} of {len(sel)}; missing: {dict(missing)}")
print(f"\n{'region':14s}{'blank':>9s}{'computed':>10s}{'from scan':>11s}{'gain':>8s}")
for lbl in REGIONS:
    bl_=np.median([r[lbl][0] for r in rows]); a_=np.median([r[lbl][1] for r in rows])
    b_=np.median([r[lbl][2] for r in rows])
    print(f"{lbl:14s}{bl_:9.2f}{a_:10.2f}{b_:11.2f}{b_-a_:+8.2f}")
w=[r["text box"][2]-r["text box"][1] for r in rows]
print(f"\ntext box, from-scan vs computed: better on {sum(1 for x in w if x>0)}/{len(w)}, "
      f"median {np.median(w):+.2f}, worst {min(w):+.2f}, best {max(w):+.2f}")
json.dump(rows,open("eval_hint.json","w"),indent=1)
