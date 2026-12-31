import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageFont
from layout_hint import read_layout, break_blocks
from render_card import measure, MPL, LEAD_RATIO, TEXTBOX
from holdout import fetch, W, H
CUT=485
sel=json.load(open("holdout_set.json"))
ok=bad=none=0
for c in sel:
    f=fetch(c)
    if not f: continue
    img=np.asarray(Image.open(f).convert("RGB").resize((W,H),Image.LANCZOS),dtype=np.float32)
    low=np.asarray(Image.fromarray(img.astype(np.uint8)).resize((CUT,round(CUT*H/W)),Image.LANCZOS).resize((W,H),Image.LANCZOS),dtype=np.float32)
    o=(c.get("oracle_text") or "").strip(); fl=(c.get("flavor_text") or "").strip()
    h=read_layout(low, LEAD_RATIO, has_oracle=bool(o), has_flavour=bool(fl))
    if not h or not h.get("size"):
        none+=1; print(f"{c['name'][:24]:24s} NO HINT"); continue
    f0=ImageFont.truetype(MPL, h["size"])
    got=break_blocks(o, fl, h, f0, h["size"], measure, box_w=TEXTBOX[3]-TEXTBOX[2])
    if got is None:
        none+=1; print(f"{c['name'][:24]:24s} hint n={h['n']} size={h['size']}  REJECTED (text too short)"); continue
    lo,lf=got; n=len(lo)+len(lf)
    ok+= n==h["n"]; bad+= n!=h["n"]
    tag="" if n==h["n"] else "  <-- MISMATCH"
    print(f"{c['name'][:24]:24s} hint n={h['n']} size={h['size']:2d} split {h['n_oracle']}  rendered {len(lo)}+{len(lf)}={n}{tag}")
print(f"\nline count matches hint: {ok}   mismatch: {bad}   no usable hint: {none}   (was 16/36)")
