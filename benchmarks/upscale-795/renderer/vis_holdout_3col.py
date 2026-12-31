"""Three-column sheet on REAL test cases: low-res scan | our rebuild | true high-res of the same card.

The 30a sheet cannot be scored -- no 30a printing has a high-res scan, which is the whole problem. But 474
low-res 2015-frame cards have a same-artwork, same-bucket printing in another set that DOES have a
`highres_scan`. Those are ground truth: same frame, same artwork, same stamp status, so the only legitimate
differences are the set symbol, the collector line and the artist credit.

That makes the real question answerable for the first time: does the rebuild beat simply upscaling the
low-res scan, measured against a true high-res target?
"""
import sys, os, json, io, urllib.request, collections, numpy as np
SP=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,SP); os.chdir(SP)
from PIL import Image, ImageDraw
from holdout import ART, W, H
from holdout_set import bucket
from rebuild_a30 import rebuild, scan, template_for
import diff_panel as DP
from layout_hint import SELF_REF_ERA, ENTERS_ERA
from rebuild2 import align_to

# Regions scored. The set symbol and the bottom credit line are EXCLUDED by construction: a different
# printing necessarily has a different symbol, collector number and artist, so scoring them would measure
# the sets differing rather than the rebuild.
# The left border is NOT scored. The rebuild replaces it with the merged template by design, so the number
# measures intended behaviour: on 30a, built-vs-its-own-input is 10.50 dB on Sol Ring and 16.55 on Serra
# Angel. Reporting it as a regression against the reference was measuring the replacement, not damage.
REGIONS = dict(title=(38, 92, 40, 700), type_bar=(592, 648, 40, 700), textbox=(655, 956, 57, 685))
HF_RATIO_MAX = 0.85   # the low-res side must actually carry less detail than the reference, else there is
                      # nothing to reconstruct. Only 24 of 113 sampled pairs qualify: `image_status` says
                      # "lowres" for many cards whose scan is nearly as sharp as the reference.
ART_WIN = (180, 560, 70, 680)
COLOURS = ("W","U","B","R","G","multi","land","artifact/colourless")

def era(c):
    """The printing-convention era `text_variants` models. Two printings on opposite sides of a boundary
    print DIFFERENT text from the same oracle, so pairing them scores a real difference as our error.

    Requiring equal `oracle_text` does not do this job: oracle text is keyed to the oracle, not the printing,
    so it is identical on 474/474 pairs. `Selfless Spirit` is tdc 2025 against pemn 2016 -- the reference
    prints "Sacrifice Selfless Spirit", ours correctly prints "this creature", and the width metric charged us
    for it. Only 184 of 474 pairs share an era.
    """
    d = c.get("released_at") or "9999"
    return (d < SELF_REF_ERA, d < ENTERS_ERA)

def col_of(c):
    ci=c.get("color_identity") or []
    if "Land" in (c.get("type_line") or ""): return "land"
    if not ci: return "artifact/colourless"
    return ci[0] if len(ci)==1 else "multi"

def fetch(c):
    return scan(c)

def hf(img, box=ART_WIN):
    """High-frequency energy in the art window; a 745px upscale of a small scan has much less."""
    from PIL import ImageFilter
    y0,y1,x0,x1=box
    g=img[y0:y1,x0:x1].mean(2)
    lo=np.asarray(Image.fromarray(np.clip(g,0,255).astype(np.uint8))
                  .filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
    return float(np.std(g-lo))

def psnr(a, b):
    m=float(np.mean((a.astype(np.float64)-b.astype(np.float64))**2))
    return 99.0 if m<=1e-9 else 10*np.log10(255.0*255.0/m)

def main():
    cards=json.load(open("default-cards.json"))
    byid={c["id"]:c for c in cards}
    pairs=[(byid[a],byid[b]) for a,b in json.load(open("holdout_pairs.json"))]
    # Every qualifying pair, sharpest-degradation first -- NOT one per colour bucket. Requiring all four
    # constraints at once (template, plain frame, matching text era, genuinely lower resolution) leaves only
    # 2 pairs at ratio<0.55 and 13 at <0.85, so there is no bucket coverage to spend. Both of the strict two
    # are 30a -> Secret Lair, which is the honest answer to "are there real test cases": the only pairs with
    # 30a-level degradation are 30a cards that got a same-artwork reprint.
    best={}
    for l,h in pairs:
        if template_for(l)[0] is None: continue
        # our templates do not model frame_effects, so a legendary/showcase frame would be rebuilt with a
        # plain one -- that is a bucket mismatch, not a renderer result
        if (l.get("frame_effects") or h.get("frame_effects")): continue
        if era(l) != era(h): continue          # the two printings must set the same text
        try: lo, rf = scan(l), scan(h)
        except Exception: continue
        r = hf(lo)/max(hf(rf), 1e-6)
        if r > HF_RATIO_MAX: continue          # low-res side is not actually low-res
        best[l["id"]]=(l,h,r)
    sel=sorted(best.values(), key=lambda t:t[2])[:8]
    print(f"{len(sel)} buckets with a template and a real high-res reference")
    SHOW=300; sh=round(SHOW*H/W); PAD=12; TOP=42
    out=Image.new("RGB",(4*SHOW+5*PAD, len(sel)*(sh+TOP)+PAD),(247,247,250))
    dr=ImageDraw.Draw(out)
    scores=[]; LAY=[]
    for i,(l,h,_) in enumerate(sel):
        built,low,hint=rebuild(l)
        if built is None: continue
        ref=fetch(h)
        # align_to(target, img) shifts IMG onto TARGET and returns img -- so the reference is the second
        # argument. Reversed, this returned the low-res scan itself, and every "vs reference" number was
        # really low-vs-shifted-low: the sheet's third column was column one again, visible as an identical
        # set symbol, and "ref lines" agreed with "low lines" on 5 of 6 cards because they WERE low's lines.
        ref_a,_,_=align_to(low, ref)
        yy=PAD+i*(sh+TOP)
        dr.text((PAD,yy+2), f"{l['name'][:40]}   [{col_of(l)}]  {l['rarity']}   detail ratio {_[0]:.2f}"
                if False else f"{l['name'][:40]}   [{col_of(l)}]  {l['rarity']}", fill=(18,18,28))
        dr.text((PAD,yy+16), f"low-res {l['set']}/{l['collector_number']}  |  rebuilt"
                             f"  |  real high-res {h['set']}/{h['collector_number']}", fill=(92,92,108))
        row=[]
        # Fourth panel differences against the REAL REFERENCE, not the input: this sheet has ground truth,
        # so "how far are we from the print" is the useful question here, where the 30a sheet can only ask
        # "how far are we from our own input".
        dpan, dsig, drms = DP.panel(built, ref_a)
        dr.text((PAD,yy+28), f"4th: ours - reference (red=ours brighter, blue=darker, +-{DP.SCALE:.0f} levels,"
                             f" blur {dsig:.2f}px, rms {drms:.1f})", fill=(120,120,135))
        for j,img in enumerate((low,built,ref_a,dpan)):
            out.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((SHOW,sh),Image.LANCZOS),
                      (PAD+j*(SHOW+PAD), yy+TOP-8))
        for rn,(y0,y1,x0,x1) in REGIONS.items():
            a=psnr(low[y0:y1,x0:x1], ref_a[y0:y1,x0:x1])
            b=psnr(built[y0:y1,x0:x1], ref_a[y0:y1,x0:x1])
            row.append((rn,a,b))
        # what the reference's own text layout says, against ours -- a measurement PSNR cannot make
        from lines import find_lines
        from layout_hint import line_extents
        wr=[(e[1]-e[0]) if e else 0 for e in line_extents(ref_a, find_lines(ref_a))]
        wo=[(e[1]-e[0]) if e else 0 for e in line_extents(built, find_lines(built))]
        wl=[(e[1]-e[0]) if e else 0 for e in line_extents(low, find_lines(low))]
        extra=(len(wr), len(wl), len(wo), sum(wo)/max(sum(wr),1), hf(low), hf(built), hf(ref_a))
        dr.text((PAD,yy+28), f"ref {len(wr)} lines | ours {len(wo)} | width ratio vs ref "
                             f"{extra[3]:.3f} | detail {extra[4]:.1f}/{extra[5]:.1f}/{extra[6]:.1f}",
                fill=(120,120,135))
        LAY.append((l["name"],)+extra)
        scores.append((l["name"], col_of(l), row))
        print(f"  {l['name'][:28]:28s} " + "  ".join(f"{rn} {a:5.2f}->{b:5.2f}" for rn,a,b in row), flush=True)
    out.save("holdout-three-column.png")
    print("saved holdout-three-column.png", out.size)
    agg=collections.defaultdict(list)
    for _,_,row in scores:
        for rn,a,b in row: agg[rn].append((a,b))
    print("\nText layout vs the REFERENCE (the measurement PSNR cannot make):")
    print(f"  {'card':26s} {'ref':>4s} {'low':>4s} {'ours':>5s} {'w-ratio':>8s}   detail low/ours/ref")
    for r in LAY:
        print(f"  {r[0][:26]:26s} {r[1]:4d} {r[2]:4d} {r[3]:5d} {r[4]:8.3f}   {r[5]:.1f} / {r[6]:.1f} / {r[7]:.1f}")
    ok=sum(1 for r in LAY if r[1]==r[3])
    print(f"  line count matches the reference on {ok}/{len(LAY)}")
    print(f"  mean |width ratio - 1| = {float(np.mean([abs(r[4]-1) for r in LAY])):.3f}")
    print("\nPSNR vs the real high-res reference, mean over buckets:")
    print(f"  {'region':12s} {'low-res':>8s} {'rebuilt':>8s} {'delta':>7s}")
    for rn in REGIONS:
        a=float(np.mean([x[0] for x in agg[rn]])); b=float(np.mean([x[1] for x in agg[rn]]))
        print(f"  {rn:12s} {a:8.2f} {b:8.2f} {b-a:+7.2f}")

if __name__=="__main__":
    main()
