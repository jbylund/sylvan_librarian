"""Full-card rebuilds beside the printed cards, using the 6-parameter text box fill.

The art window carries the real high-res artwork (a separate mechanism), so what is being judged here is
the frame, the bars, the text layout and the text box fill -- not the art.
"""
import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from holdout import fetch, score, region_mask, REGIONS, ART, W, H
from holdout_set import bucket
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from watermark import transfer
import gradient_fill as G
LOWRES_W=485
SHOW_W=300
def degrade(a):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        .resize((LOWRES_W,round(LOWRES_W*H/W)),Image.LANCZOS).resize((W,H),Image.LANCZOS),dtype=np.float32)
names=sys.argv[1:] or ["Mystic Gate","Dovin's Dismissal","Juggernaut","Kirtar's Wrath","Guttersnipe","Dig Through Time"]
sel={c["name"]:c for c in json.load(open("holdout_set.json"))}
m=region_mask(*REGIONS["text box"])
cells=[]
for nm in names:
    c=sel[nm]; bk=bucket(c)
    tp=f"tmplH_{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}.npy"
    real=np.asarray(Image.open(fetch(c)).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    bl,_,_=align_to(real,np.load(tp).astype(np.float32))
    ay0,ay1,ax0,ax1=ART; base=bl.copy(); base[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    low=degrade(real)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    bs=G.fill(transfer(base,low,box=None,keep=ART), low, terms="lr")
    if bk[4]=="pt": bs=G.recolour_pt(bs, low)
    built=render(bs, c, hint=h)
    tint=G.fit_tint(low, terms="lr")
    L=tint[tint.shape[0]//2, 5].round().astype(int); R=tint[tint.shape[0]//2,-5].round().astype(int)
    cells.append((nm, real, low, built, L, R, float(score(built,real,m)[0])))
    print(f"{nm:22s} left #{L[0]:02x}{L[1]:02x}{L[2]:02x}  right #{R[0]:02x}{R[1]:02x}{R[2]:02x}  "
          f"text box {cells[-1][6]:.2f} dB", flush=True)
sw=SHOW_W; sh=round(SHOW_W*H/W); PAD=10; TOP=30; COLS=3
rows=(len(cells)+COLS-1)//COLS
out=Image.new("RGB",(COLS*(3*sw+PAD)+PAD, rows*(sh+TOP+PAD)+PAD),(246,246,249))
dr=ImageDraw.Draw(out)
for i,(nm,real,low,built,L,R,ps) in enumerate(cells):
    cx,cy=i%COLS,i//COLS
    xx=PAD+cx*(3*sw+PAD); yy=PAD+cy*(sh+TOP+PAD)
    dr.text((xx,yy+2), f"{nm}   printed | low-res input | rebuilt", fill=(20,20,30))
    dr.text((xx,yy+14), f"box tint  L #{L[0]:02x}{L[1]:02x}{L[2]:02x}  R #{R[0]:02x}{R[1]:02x}{R[2]:02x}", fill=(90,90,105))
    for j,img in enumerate((real,low,built)):
        out.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((sw,sh),Image.LANCZOS),
                  (xx+j*sw, yy+TOP))
out.save("full-cards-6param.png"); print("saved full-cards-6param.png", out.size)
