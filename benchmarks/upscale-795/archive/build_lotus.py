"""Rebuild 30a #228 Black Lotus on the 80-donor blank template.

Every region comes from real data:
  frame   - blank template for its bucket (2015 / black / artifact / no-box / stamped), bars cleaned
  artwork - o90p #2, another printing of the same illustration, registered onto the art window
  text    - name and oracle text re-rendered from the strings in Beleren Bold / MPlantin
  {0}     - median of the high-res Artifact cards that also cost {0}
  30A-only- "30TH EDITION" wordmark and the bottom lines kept from the scan; no donor exists
"""
import sys, os, json, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP); os.chdir(SP)
from PIL import Image, ImageFont, ImageDraw, ImageFilter
from frame_template import rgb, ps, fshift, edge_pos, H, W
from rebuild2 import align_to, feather, lowf, inpaint, BEL, MPL, KEEP_30A
from rebuild import smooth

ART        = (118, 575, 58, 685)    # read off the frame's own inner rules
COLOUR_CUT = 40                     # px-equivalent: below this we keep 30A's tone
ZERO_BOX   = (44, 102, 604, 714)    # right cap + {0} symbol, taken together
# The tap symbol is a black arrow on a light grey disc. Rather than reinventing that styling from the
# mana font (whose glyphs are the inner symbol only, no disc), lift it whole from one sharp donor.
TAP_SRC    = ("tapsym/afc_211.webp", 689)   # donor, and the row its tap symbol sits on
TAP_HALF   = 22                     # px half-height of the patch
TAP_X      = (58, 94)     # symbol only. Wider drags in the donor's own punctuation: at 112 it
                          # imported a colon from "{T}:" onto a card whose text reads "{T},".
# The template erases the type line along with the set symbol, so it MUST be re-rendered. Size and
# baseline solved the same way as the others: match rendered ink width to the original's measured width.
TEXT = [("Black Lotus",                         BEL, 36.75,  74,  94, "title"),
        ("Artifact",                            BEL, 29.50,  68, 624, "title"),
        # left=96, not 86: the width-based fit for this line was contaminated by the tap symbol, which
            # the blurred original merges with the comma into one ink run (x 59-108). The donor symbol
            # occupies x 64-92, so a comma at 86 lands underneath it.
        (", Sacrifice Black Lotus: Add three",  MPL, 37.50,  96, 800, "oracle"),
        ("mana of any one color.",              MPL, 36.75,  67, 841, "oracle")]

tgt = rgb("lotus/target_30a_228.png")
blank = np.load("tmpl_2015_artifact_none_stamp.npy").astype(np.float32)
blank, dy, dx = align_to(tgt, blank)
print(f"template aligned to 30a: dy={dy:+.3f} dx={dx:+.3f}")

out = lowf(tgt) + (blank - lowf(blank))          # template structure, 30A's own tone

y0, y1, x0, x1 = ART
a = json.load(open("art_align4.json"))
im = Image.open("lotus/art_o90p_2.png").convert("RGB")
S = np.asarray(im.resize((int(round(745*a["sx"])), int(round(1040*a["sy"]))), Image.LANCZOS), dtype=np.float32)
art = S[a["oy"]:a["oy"]+(y1-y0), a["ox"]:a["ox"]+(x1-x0)].astype(np.float32)
def lpr(v, cut):
    h, w = v.shape[:2]; c = max(4, int(round(cut)))
    return np.asarray(Image.fromarray(np.clip(v,0,255).astype(np.uint8))
        .resize((c, max(4, round(c*h/w))), Image.LANCZOS).resize((w,h), Image.LANCZOS), dtype=np.float32)
band = int(485*(x1-x0)/W)
rdy, rdx = ps(lpr(tgt[y0:y1, x0:x1], band).mean(2), lpr(art, band).mean(2))
print(f"art residual refine: dy={rdy:+.2f} dx={rdx:+.2f}")
art = fshift(art, rdy, rdx)
out[y0:y1, x0:x1] = lowf(tgt[y0:y1, x0:x1]) + (art - lowf(art))

# {0} from the symbol-ALIGNED merge. Registering the 22 donors on the card border instead left the
# symbol jagged and colour-fringed; registering on the symbol itself fixes it. (A sharpness metric
# preferred the border-aligned version -- it was rewarding the jaggedness.)
zsym, _, _ = align_to(tgt, np.load("zero_sym2.npy"))
zm = feather((H, W), [ZERO_BOX], 4)
out = out*(1-zm[...,None]) + (lowf(out) + (zsym - lowf(zsym)))*zm[...,None]

# tap symbol: locate 30A's own (blurry) one, then paste the donor's over it, colour-matched
band = tgt[700:900, TAP_X[0]:TAP_X[1]].mean(2)
tap_y = int(np.argmin(band.min(1))) + 700
src = np.asarray(Image.open(TAP_SRC[0]).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32)
patch = src[TAP_SRC[1]-TAP_HALF:TAP_SRC[1]+TAP_HALF, TAP_X[0]:TAP_X[1]].astype(np.float32)
dst = (slice(tap_y-TAP_HALF, tap_y+TAP_HALF), slice(TAP_X[0], TAP_X[1]))
# match on the patch BORDER only: lowf() over-smooths a patch this small and leaves a visible box
edge = np.concatenate([patch[:3].reshape(-1,3), patch[-3:].reshape(-1,3),
                       patch[:,:3].reshape(-1,3), patch[:,-3:].reshape(-1,3)])
dedge = np.concatenate([out[dst][:3].reshape(-1,3), out[dst][-3:].reshape(-1,3),
                        out[dst][:,:3].reshape(-1,3), out[dst][:,-3:].reshape(-1,3)])
patch = patch + (dedge_mean := dedge_mean if False else dedge.mean(0)) - edge.mean(0)
tm = feather((H, W), [(tap_y-TAP_HALF, tap_y+TAP_HALF, TAP_X[0], TAP_X[1])], 6)[dst][..., None]
out[dst] = out[dst]*(1-tm) + patch*tm
print(f"tap symbol: 30a row {tap_y}, donor {TAP_SRC[0]} row {TAP_SRC[1]}")

r1 = rgb("imgsV/dsk_96.png"); r2 = rgb("imgsV/dsk_122.png")
INK = {"title":  np.percentile(r1[30:72, 52:560].reshape(-1,3), 1.5, axis=0),
       "oracle": np.percentile(r2[664:900, 58:690].reshape(-1,3), 1.0, axis=0)}
SS = 4
for text, font, size, left, base, kind in TEXT:
    f = ImageFont.truetype(font, int(round(size*SS)))
    bb = f.getbbox(text)
    lay = Image.new("L", (W*SS, H*SS), 0)
    ImageDraw.Draw(lay).text((left*SS-bb[0], base*SS-bb[3]), text, font=f, fill=255)
    al = (np.asarray(lay.resize((W,H), Image.BOX), dtype=np.float32)/255.)[...,None]
    out = out*(1-al) + np.asarray(INK[kind], dtype=np.float32)*al


m = feather((H, W), KEEP_30A, 5)
out = out*(1-m[...,None]) + tgt*m[...,None]
out = np.clip(out, 0, 255)
np.save("LOTUS_NEW.npy", out)
Image.fromarray(out.astype(np.uint8)).save("lotus_new.png")

BEV = (slice(636,668), slice(140,600)); FLAT = (slice(690,760), slice(180,520))
def sc(x):
    g = x[BEV].mean(2); s = float(np.abs(np.diff(g,axis=0)).max(axis=0).mean())
    r = x[FLAT].astype(np.float32)
    return s, float((r - smooth(r,9,2)).std())
prev = np.load("FINAL19.npy")
print(f"\n{'build':26s}{'bevel edge contrast':>21s}{'flat noise':>12s}")
for nm, x in (("30a as-served", tgt), ("previous (82-donor)", prev), ("new (80-donor template)", out)):
    s, n = sc(x); print(f"{nm:26s}{s:21.2f}{n:12.2f}")
