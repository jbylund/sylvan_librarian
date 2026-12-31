"""Zoom on the text box's lower half plus the P/T box: where the region refactor's fixes land.

The horizontal band ran the full box width at the P/T box's top rule (y~931-935), so a wide crop of the
lower box is what shows whether it is gone.
"""
import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from rebuild_a30 import rebuild, template_for
CROP=(880, 995, 55, 712)      # lower text box through the P/T box and stamp
Z=3
cards=json.load(open("default-cards.json"))
by={c["name"]:c for c in cards if c.get("set")=="30a" and c.get("frame")=="2015"}
names=sys.argv[1:] or ["Mahamoti Djinn","Birds of Paradise","Royal Assassin","Howling Mine"]
y0,y1,x0,x1=CROP; bh,bw=(y1-y0)*Z,(x1-x0)*Z; PAD=8; TOP=18
rows=[]
for nm in names:
    built,low,h=rebuild(by[nm])
    rows.append((f"{nm} - low-res input", low))
    rows.append((f"{nm} - rebuilt", built))
out=Image.new("RGB",(bw+2*PAD,len(rows)*(bh+TOP)+PAD),(250,250,252)); dr=ImageDraw.Draw(out)
for i,(lbl,img) in enumerate(rows):
    yy=PAD+i*(bh+TOP); dr.text((PAD,yy+3),lbl,fill=(20,20,30))
    out.paste(Image.fromarray(np.clip(img[y0:y1,x0:x1],0,255).astype(np.uint8)).resize((bw,bh),Image.NEAREST),
              (PAD,yy+TOP))
out.save("a30-band-check.png"); print("saved a30-band-check.png", out.size)
