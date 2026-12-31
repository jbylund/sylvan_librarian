import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from holdout import fetch, ART, W, H
from holdout_set import bucket
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from eval_hint import degrade
from watermark import transfer
BOX=(640,975,44,700)
sel={c["name"]:c for c in json.load(open("holdout_set.json"))}
LBL=["real high-res","low-res input (485px)","bucket template only","+ layout from the scan","+ low-freq colour from the scan"]
panels=[]
for nm in ["Dovin's Dismissal","Mystic Gate","Misdirection"]:
    c=sel[nm]; bk=bucket(c)
    tp=f"tmplH_{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}.npy"
    real=np.asarray(Image.open(fetch(c)).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    bl,_,_=align_to(real,np.load(tp).astype(np.float32))
    ay0,ay1,ax0,ax1=ART; base=bl.copy(); base[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    low=degrade(real)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    y0,y1,x0,x1=BOX
    panels.append((nm,[real[y0:y1,x0:x1], low[y0:y1,x0:x1], base[y0:y1,x0:x1],
                       render(base,c,hint=h)[y0:y1,x0:x1],
                       render(transfer(base,low,box=None,keep=ART),c,hint=h)[y0:y1,x0:x1]]))
bw,bh=BOX[3]-BOX[2],BOX[1]-BOX[0]; PAD=12; TOP=26
out=Image.new("RGB",(5*bw+6*PAD, len(panels)*(bh+TOP+PAD)+PAD),(248,248,250))
d=ImageDraw.Draw(out)
for r,(nm,row) in enumerate(panels):
    yy=PAD+r*(bh+TOP+PAD)
    for i,img in enumerate(row):
        xx=PAD+i*(bw+PAD)
        d.text((xx,yy+4), f"{nm} - {LBL[i]}" if i==0 else LBL[i], fill=(40,40,50))
        out.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)),(xx,yy+TOP))
out.save("lowf-colour-compare.png"); print("lowf-colour-compare.png", out.size)
