"""Before/after de-ghosting for one bucket: template only, then a card rendered on each.

Usage: vis_deghost.py <bucket-slug> <card name> [out.png]
"""
import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw, ImageFilter
import build_templates as B
from holdout_set import bucket
from holdout import fetch, ART, W, H
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout
from eval_hint import degrade
from watermark import transfer
SLUG=sys.argv[1] if len(sys.argv)>1 else "artifact_pt_plain"
NAME=sys.argv[2] if len(sys.argv)>2 else "Juggernaut"
OUT=sys.argv[3] if len(sys.argv)>3 else f"deghost-{SLUG}.png"
Z=2; BOX=(655,835,62,698)
def ghost(a):
    r=a[660:950,78:676].mean(2)
    bg=np.asarray(Image.fromarray(r.astype(np.uint8)).filter(ImageFilter.GaussianBlur(24)),dtype=np.float32)
    d=(bg-r).clip(0,None); return d.mean(),(d>8).mean()*100
c={x["name"]:x for x in json.load(open("holdout_set.json"))}[NAME]
excl={(c["set"],c["collector_number"])}
d=f"bkH_{SLUG}"; paths=[]
for f in sorted(os.listdir(d)):
    if not f.endswith((".webp",".png",".jpg")): continue
    s_,cn=f.rsplit(".",1)[0].split("_",1)
    if (s_,cn) in excl: continue
    paths.append(f"{d}/{f}")
st=B.aligned_stack(paths[:40])
before=np.median(st,0).astype(np.float32)
for g in B.BARS_2015.values(): before,_=B.fill_bar(before,**g)
after=B.deghost_textbox(before, st)
real=np.asarray(Image.open(fetch(c)).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
low=degrade(real)
o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
def full(t):
    bl,_,_=align_to(real,t); ay0,ay1,ax0,ax1=ART
    b=bl.copy(); b[ay0:ay1,ax0:ax1]=real[ay0:ay1,ax0:ax1]
    return render(transfer(b,low,box=None,keep=ART),c,hint=h)
gb_,ga_=ghost(before),ghost(after)
rows=[(f"real high-res",real),
      (f"template: plain median  (ghost {gb_[0]:.2f}, {gb_[1]:.2f}% >8)",before),
      (f"template: de-ghosted  (ghost {ga_[0]:.2f}, {ga_[1]:.2f}% >8)",after),
      ("rendered on the plain-median template",full(before)),
      ("rendered on the de-ghosted template",full(after))]
bh,bw=(BOX[1]-BOX[0])*Z,(BOX[3]-BOX[2])*Z; PAD=10; TOP=22
out=Image.new("RGB",(bw+2*PAD,len(rows)*(bh+TOP)+PAD),(250,250,252)); dr=ImageDraw.Draw(out)
y0,y1,x0,x1=BOX
for i,(lbl,img) in enumerate(rows):
    yy=PAD+i*(bh+TOP)
    dr.text((PAD,yy+3), f"{NAME} ({SLUG}) - {lbl}", fill=(25,25,35))
    out.paste(Image.fromarray(np.clip(img[y0:y1,x0:x1],0,255).astype(np.uint8)).resize((bw,bh),Image.NEAREST),(PAD,yy+TOP))
out.save(OUT); print("saved", OUT, out.size)
