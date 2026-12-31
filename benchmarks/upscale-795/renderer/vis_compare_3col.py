"""Three-column comparison for one 30a card per colour.

  1. the 30a low-res scan -- our actual input
  2. our reconstruction from that scan plus the bucket template
  3. a HIGH-RES 2015-frame printing of the same card from another set
  4. a signed difference between our reconstruction and the low-res input -- see diff_panel.py

Column 3 is the closest thing to a target that exists. 30a is lowres in every printing, so there is no
high-res version of these cards to score against; the nearest reference is the same card printed at high
resolution elsewhere. Artwork matches on only three of the seven -- 30a uses the original Alpha art and
modern high-res reprints commissioned new art -- so each row is labelled with whether the art and the foil
stamp match.
"""
import sys, os, json, io, urllib.request, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from rebuild_a30 import rebuild, scan
import diff_panel as DP
from holdout import W, H

CLEAN = {"expansion","core","masters","commander","draft_innovation","starter"}
# The List (plst) has set_type "masters" but a different bottom-line layout, so exclude it by code.
SKIP_SETS = {"plst", "sld"}
BASE  = "https://d1hot9ps2xugbc.cloudfront.net/img"
SHOW  = 300

def cg(c):
    tl=c.get("type_line") or ""; cols=c.get("colors") or []
    if "Land" in tl: return "land"
    if not cols: return "artifact"
    if len(cols)==1: return cols[0]
    return "multicolor"
def stamped(c): return c.get("rarity") in ("rare","mythic","special","bonus")
def creature(c): return "Creature" in (c.get("type_line") or "")

def ref_image(c):
    """High-res reference, from Scryfall's own png (our CDN only carries what we host)."""
    u=(c.get("image_uris") or {}).get("png") or (c.get("image_uris") or {}).get("large")
    if not u: return None
    p=f"refimg_{c['set']}_{c['collector_number'].replace('/','-')}.png"
    if not os.path.exists(p):
        req=urllib.request.Request(u, headers={"User-Agent":"sylvan-librarian-research/1.0"})
        with urllib.request.urlopen(req, timeout=40) as r: open(p,"wb").write(r.read())
    im=Image.open(p).convert("RGB")
    return np.asarray(im.resize((W,H), Image.LANCZOS), dtype=np.float32)

if __name__=="__main__":
    cards=json.load(open("default-cards.json"))
    a30=[c for c in cards if c.get("set")=="30a" and c.get("frame")=="2015"]
    import collections
    pool=collections.defaultdict(list)
    for c in cards:
        if (c.get("image_status")=="highres_scan" and c.get("frame")=="2015"
            and c.get("border_color")=="black" and c.get("layout")=="normal"
            and not c.get("frame_effects") and not c.get("full_art")
            and c.get("set")!="30a" and c.get("lang")=="en"
            and c.get("set_type") in CLEAN and c.get("set") not in SKIP_SETS
            and not c.get("promo")):
            pool[c.get("oracle_id")].append(c)
    pick={}
    for c in a30:
        g=cg(c); m=pool.get(c.get("oracle_id")) or []
        m=sorted(m, key=lambda x:(x.get("illustration_id")!=c.get("illustration_id"),
                                  stamped(x)!=stamped(c), creature(x)!=creature(c)))
        if not m: continue
        sc=(m[0].get("illustration_id")==c.get("illustration_id"), stamped(m[0])==stamped(c))
        if g not in pick or sc > pick[g][2]: pick[g]=(c, m[0], sc)

    order=[g for g in ("W","U","B","R","G","artifact","land") if g in pick]
    sh=round(SHOW*H/W); PAD=12; TOP=32
    out=Image.new("RGB",(4*SHOW+5*PAD, len(order)*(sh+TOP+PAD)+PAD),(246,246,249))
    dr=ImageDraw.Draw(out)
    for i,g in enumerate(order):
        c,m,sc=pick[g]
        built,low,h=rebuild(c)
        ref=ref_image(m)
        yy=PAD+i*(sh+TOP+PAD)
        dr.text((PAD,yy+2), f"{g}   {c['name']}  (30a #{c['collector_number']}, {c['rarity']})", fill=(20,20,30))
        diff, sig, rms = DP.panel(built, low)
        dr.text((PAD,yy+15), f"low-res 30a input   |   our reconstruction   |   high-res {m['set']}/"
                             f"{m['collector_number']} ({m['rarity']})"
                             f"  same art: {'yes' if sc[0] else 'NO'},  same stamp: {'yes' if sc[1] else 'NO'}"
                             f"   |   ours - input (red=ours brighter, blue=darker, "
                             f"+-{DP.SCALE:.0f} levels, blur {sig:.2f}px, rms {rms:.1f})",
                fill=(95,95,110))
        for j,img in enumerate((low, built, ref, diff)):
            if img is None: continue
            out.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((SHOW,sh),Image.LANCZOS),
                      (PAD+j*(SHOW+PAD), yy+TOP))
        print(f"  {g:9s} {c['name'][:24]:24s} ref {m['set']}/{m['collector_number']}"
              f" art={'same' if sc[0] else 'diff'} stamp={'same' if sc[1] else 'diff'}", flush=True)
    out.save("a30-three-column.png"); print("saved a30-three-column.png", out.size)
