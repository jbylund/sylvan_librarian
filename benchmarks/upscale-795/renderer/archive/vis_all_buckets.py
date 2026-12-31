"""Contact sheet: the de-ghosted text box of every built template, with its ghost figures."""
import sys, os, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw, ImageFilter
BOX=(655,900,62,698)
def ghost(a):
    r=a[660:950,78:676].mean(2)
    bg=np.asarray(Image.fromarray(r.astype(np.uint8)).filter(ImageFilter.GaussianBlur(24)),dtype=np.float32)
    d=(bg-r).clip(0,None); return d.mean(),(d>8).mean()*100
items=[]
for f in sorted(os.listdir(".")):
    if f.startswith("tmplH_") and f.endswith(".npy"):
        a=np.load(f).astype(np.float32); items.append((f[6:-4], a, ghost(a)))
items.sort(key=lambda t:-t[2][0])
y0,y1,x0,x1=BOX; bh,bw=y1-y0,x1-x0
COLS=3; PAD=8; TOP=18
rows=(len(items)+COLS-1)//COLS
out=Image.new("RGB",(COLS*(bw+PAD)+PAD, rows*(bh+TOP+PAD)+PAD),(246,246,249))
dr=ImageDraw.Draw(out)
for i,(nm,a,g) in enumerate(items):
    cx,cy=i%COLS,i//COLS
    xx=PAD+cx*(bw+PAD); yy=PAD+cy*(bh+TOP+PAD)
    dr.text((xx,yy+3), f"{nm}   ghost {g[0]:.2f}  {g[1]:.2f}% >8", fill=(25,25,35))
    out.paste(Image.fromarray(np.clip(a[y0:y1,x0:x1],0,255).astype(np.uint8)),(xx,yy+TOP))
out.save("textbox-all-buckets.png"); print("saved textbox-all-buckets.png", out.size, len(items),"buckets")
