import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from holdout import fetch, ART, W, H
from holdout_set import bucket
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from watermark import transfer
import gradient_fill as G
def degrade(a,CUT=485):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((CUT,round(CUT*H/W)),Image.LANCZOS).resize((W,H),Image.LANCZOS),dtype=np.float32)
V=(650,900,58,700); Z=1
sel={c["name"]:c for c in json.load(open("holdout_set.json"))}
panels=[]
for nm in ["Mystic Gate","Dovin's Dismissal","Juggernaut"]:
    c=sel[nm]; bk=bucket(c)
    tp=f"tmplH_{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}.npy"
    real=np.asarray(Image.open(fetch(c)).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    bl,_,_=align_to(real,np.load(tp).astype(np.float32))
    ay0,ay1,ax0,ax1=ART; base=bl.copy(); base[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    low=degrade(real)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    cur=transfer(base,low,box=None,keep=ART)
    row=[("real",real),("donor merge (de-ghosted)",cur),
         ("gradient fill + grain",G.fill(cur,low)),("gradient fill, no grain",G.fill(cur,low,grain=False)),
         ("rendered on gradient fill",render(G.fill(cur,low),c,hint=h))]
    panels.append((nm,row))
y0,y1,x0,x1=V; bh,bw=y1-y0,x1-x0; PAD=8; TOP=18
COLS=5
out=Image.new("RGB",(COLS*(bw+PAD)+PAD, len(panels)*(bh+TOP+PAD)+PAD),(248,248,251))
dr=ImageDraw.Draw(out)
for r,(nm,row) in enumerate(panels):
    yy=PAD+r*(bh+TOP+PAD)
    for i,(lbl,img) in enumerate(row):
        xx=PAD+i*(bw+PAD)
        dr.text((xx,yy+3), f"{nm} - {lbl}" if i==0 else lbl, fill=(25,25,35))
        out.paste(Image.fromarray(np.clip(img[y0:y1,x0:x1],0,255).astype(np.uint8)),(xx,yy+TOP))
out.save("gradient-fill-compare.png"); print("saved", out.size)
