"""Rebuild 30a cards from their own low-res scan plus their bucket template. The actual deliverable.

There is no high-res reference for any 30a printing -- every one is lowres, which is the whole problem --
so this cannot be scored against ground truth. It is judged by eye against the low-res input, and the
hold-out set on 2015-frame cards that DO have high-res scans is what validates the method.

The artwork is left as the upscaled low-res art. Frame, bars, text and boxes are rebuilt; art is a
separate mechanism (Real-ESRGAN measured +1.16 dB on the art window earlier in this work).
"""
import sys, os, json, io, urllib.request, urllib.parse, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image
from holdout import ART, W, H
from holdout_set import bucket
from rebuild2 import align_to
from render_card import render, LEAD_RATIO
from layout_hint import read_layout, plausible
from watermark import transfer
import gradient_fill as G
import bottom_lines as BL
import holo_stamp as HS
import set_symbol as SS
from render_card import BEL
BASE="https://d1hot9ps2xugbc.cloudfront.net/img"
CACHE="a30img"

def scan(c):
    os.makedirs(CACHE, exist_ok=True)
    # keyed on SET as well as collector number: the hold-out pairs draw two different printings and a
    # number-only key silently served one set's scan for the other's
    p=f"{CACHE}/{c['set']}-{c['collector_number'].replace('/','_')}.webp"
    if not os.path.exists(p):
        # percent-encode the collector number: star-numbered printings carry U+2605, which cannot be
        # ASCII-encoded into a request line and raised UnicodeEncodeError rather than a fetch failure
        _cn = urllib.parse.quote(str(c["collector_number"]), safe="")
        with urllib.request.urlopen(f"{BASE}/{c['set']}/{_cn}/1/745.webp", timeout=30) as r:
            open(p,"wb").write(r.read())
    a=Image.open(p).convert("RGB")
    if a.size != (W,H): a=a.resize((W,H), Image.LANCZOS)
    return np.asarray(a, dtype=np.float32)

def template_for(c):
    """Bucket template, falling back to the generic land template until per-colour ones are built.

    `framecolour` now splits lands by produced colour, so the key is e.g. `land_B`. Those templates do not
    exist yet, and returning None would silently drop every land from the renderer. So fall back to the old
    shared `land` template: no better than before for lands, but nothing regresses, and each colour starts
    being served correctly the moment its template is built.
    """
    bk=bucket(c)
    stamp='stamp' if bk[5] else 'plain'
    for col in (bk[3], "land") if str(bk[3]).startswith("land_") else (bk[3],):
        p=f"tmplH_{col}_{bk[4]}_{stamp}.npy"
        if os.path.exists(p):
            return np.load(p).astype(np.float32), bk
    return None, bk

def rebuild(c):
    low=scan(c)
    tm,bk=template_for(c)
    if tm is None: return None, low, None
    base,_,_=align_to(low, tm)
    ay0,ay1,ax0,ax1=ART
    base[ay0:ay1,ax0:ax1]=low[ay0:ay1,ax0:ax1]          # keep the card's own art
    base=transfer(base, low, box=None, keep=ART)         # colour/cast from the scan
    base=G.fill(base, low, terms="lr", has_pt=(bk[4]=="pt"))                   # text box tint
    if bk[4]=="pt": base=G.paint_pt(base, low)
    base=BL.paint(base, low, {**c, 'artist': c.get('artist'), 'released_at': c.get('released_at')}, BEL)
    if BL.has_stamp(c):
        # prefer the stacked matte, which carries the stamp AND its black surround at the measured 55x80
        # extent; fall back to the single-scan sprite for eras whose matte is not yet trustworthy
        m=HS.paint_matte(base, c)
        base=m if m is not None else HS.paint(base, low)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl), oracle=o)
    out=render(base, c, hint=h if plausible(h) else None)
    # Set symbol last, so it sits ON TOP of the type line the way the print does. The donor merge always
    # destroys it -- every donor is a different set -- so before this every card carried a blank there.
    sp=SS.sprite_for(c)
    if sp is not None: out=SS.paint(out, sp[0], sp[1])
    return out, low, h

if __name__=="__main__":
    cards=json.load(open("default-cards.json"))
    a30=[c for c in cards if c.get("set")=="30a" and c.get("frame")=="2015"]
    a30.sort(key=lambda c:int(''.join(ch for ch in c["collector_number"] if ch.isdigit()) or 0))
    names=sys.argv[1:]
    sel=[c for c in a30 if c["name"] in names] if names else a30[::30][:8]
    from PIL import ImageDraw
    SHOW=330; sh=round(SHOW*H/W); PAD=10; TOP=28; COLS=4
    rows=(len(sel)+COLS-1)//COLS
    out=Image.new("RGB",(COLS*(2*SHOW+PAD)+PAD, rows*(sh+TOP+PAD)+PAD),(246,246,249))
    dr=ImageDraw.Draw(out)
    for i,c in enumerate(sel):
        built,low,h=rebuild(c)
        if built is None: print(f"  {c['name']}: no template"); continue
        cx,cy=i%COLS,i//COLS
        xx=PAD+cx*(2*SHOW+PAD); yy=PAD+cy*(sh+TOP+PAD)
        dr.text((xx,yy+2), f"{c['name'][:34]}  ({c['rarity']})", fill=(20,20,30))
        dr.text((xx,yy+14), f"low-res input | rebuilt   hint n={h['n'] if h else '-'}", fill=(95,95,110))
        for j,img in enumerate((low,built)):
            out.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((SHOW,sh),Image.LANCZOS),
                      (xx+j*SHOW, yy+TOP))
        print(f"  {c['name'][:26]:26s} {c['rarity']:8s} hint n={h['n'] if h else '-'}", flush=True)
    out.save("a30-rebuilt.png"); print("saved a30-rebuilt.png", out.size)
