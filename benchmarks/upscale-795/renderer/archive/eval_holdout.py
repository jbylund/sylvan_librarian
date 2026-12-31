"""Score the renderer over the wide hold-out set, per region and per text feature."""
import sys, os, json, collections, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image
from holdout import fetch, score, region_mask, REGIONS, ART, W, H
from holdout_set import bucket, shape
from rebuild2 import align_to
from render_card import render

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
    built=render(base,c)
    rec={"name":c["name"],"bucket":slug,"shape":shape(c)}
    for lbl,(y0,y1,x0,x1) in REGIONS.items():
        m=region_mask(y0,y1,x0,x1)
        p0,_=score(base,real,m); p1,_=score(built,real,m)
        rec[lbl]=(float(p0),float(p1))
    rows.append(rec)
    np.save(f"ho_{c['set']}_{c['collector_number']}.npy",built)
    print(f"  {c['name'][:24]:26s} " + "  ".join(f"{k.split()[0][:4]} {rec[k][1]-rec[k][0]:+5.2f}" for k in REGIONS), flush=True)
print(f"\nscored {len(rows)} of {len(sel)}; missing: {dict(missing)}")
print(f"\n{'region':14s}{'blank':>9s}{'rendered':>10s}{'delta':>8s}")
for lbl in REGIONS:
    b=np.median([r[lbl][0] for r in rows]); q=np.median([r[lbl][1] for r in rows])
    print(f"{lbl:14s}{b:9.2f}{q:10.2f}{q-b:+8.2f}")
print("\ntext box delta by feature:")
feat=collections.defaultdict(list)
for r in rows:
    for t in r["shape"]: feat[t].append(r["text box"][1]-r["text box"][0])
for t,v in sorted(feat.items(), key=lambda kv:-len(kv[1])):
    print(f"  {t:14s} n={len(v):2d}  median {np.median(v):+6.2f}")
json.dump(rows,open("eval_holdout.json","w"),indent=1)
