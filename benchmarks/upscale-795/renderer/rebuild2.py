"""Rebuild 30a #228 from a blank template merged out of matched high-res donors.

Pipeline:
  1. blank    = median of N aligned donors matched on type/border/frame/stamp.
               Frame, type line and holo stamp survive; all varying text averages to background.
  2. colour   = the blank's structure carried onto 30A's own tone.
  3. artwork  = registered transplant from another printing of the same illustration.
  4. text     = name and oracle text re-rendered from the strings; {0} from a zero-cost donor merge.
  5. 30A-only = "30TH EDITION" wordmark and the bottom lines kept from the original scan.
"""
import json, sys, numpy as np
from PIL import Image, ImageFilter, ImageFont, ImageDraw
SP = "SCRATCHPAD"
sys.path.insert(0, SP)
from frame_template import rgb, ps, fshift, edge_pos, H, W
from rebuild import smooth

ART        = (118, 575, 58, 685)   # true art window, read off the frame's own inner rules
TITLE_BAR  = (58, 102, 50, 712)    # bar interior only -- must not include the bar's rules
BLUR_K     = 31
BEL = f"{SP}/package/Beleren2016-Bold.ttf"
MPL = "fonts/mplantin.otf"
# kept from the 30A scan: unique to the set, or text we have not re-rendered yet
KEEP_30A = [(584, 636, 588, 712),      # "30TH EDITION" wordmark
            (944, 1024,  0, 745)]      # collector line, set code, artist, copyright
LM = {"title top":("h",slice(38,66),slice(200,540)), "art top":("h",slice(98,126),slice(200,540)),
      "art bottom":("h",slice(568,596),slice(200,540)), "textbox top":("h",slice(634,662),slice(200,540)),
      "textbox bot":("h",slice(936,964),slice(200,540)), "left bevel":("v",slice(700,900),slice(40,78)),
      "right bevel":("v",slice(700,900),slice(666,704))}

def lowf(a): return smooth(a.astype(np.float32), BLUR_K, 3)

def inpaint(img, zone, top, bot, thresh=1.5, grow=9):
    """Remove residual dark ghosts: per-column ramp between ink-free rows, plus a
    normalised-convolution residual fill so level and texture match."""
    y0,y1,x0,x1 = zone
    src = img[y0:y1, x0:x1].astype(np.float32)
    t = img[top[0]:top[1], x0:x1].mean(0); b = img[bot[0]:bot[1], x0:x1].mean(0)
    ymt = (top[0]+top[1]-1)/2.; ymb = (bot[0]+bot[1]-1)/2.
    wv = ((np.arange(y0,y1,dtype=np.float32)-ymt)/(ymb-ymt)).clip(0,1)[:,None,None]
    bg = (t[None]*(1-wv) + b[None]*wv).astype(np.float32)
    dark = ((bg-src).mean(2) > thresh).astype(np.uint8)*255
    m = (np.asarray(Image.fromarray(dark).filter(ImageFilter.MaxFilter(grow))
         .filter(ImageFilter.GaussianBlur(2)), dtype=np.float32)/255.)[...,None]
    known = (1.0-m).astype(np.float32)
    bg = bg + smooth(((src-bg)*known).astype(np.float32)) / np.maximum(
              smooth(np.repeat(known,3,axis=2).astype(np.float32)), 1e-3)
    out = img.copy(); out[y0:y1,x0:x1] = src*(1-m) + bg*m
    return out

def align_to(target, img):
    """Place img on target by one global shift from sub-pixel edge landmarks."""
    T = {k: edge_pos(target, ys, xs, ax) for k,(ax,ys,xs) in LM.items()}
    M = {k: edge_pos(img,    ys, xs, ax) for k,(ax,ys,xs) in LM.items()}
    dy = -np.mean([M[k]-T[k] for k in ("title top","art top","art bottom","textbox top","textbox bot")])
    dx = -np.mean([M[k]-T[k] for k in ("left bevel","right bevel")])
    img = np.ascontiguousarray(img.astype(np.float32))
    out = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(img[...,c]), mode="F")
        .transform((W,H), Image.AFFINE, (1,0,-dx,0,1,-dy), Image.BICUBIC), dtype=np.float32)
        for c in range(3)], -1)
    return out, dy, dx

def feather(shape, boxes, fpx=6):
    m = np.zeros(shape, dtype=np.float32)
    for y0,y1,x0,x1 in boxes: m[y0:y1,x0:x1] = 1.0
    return np.asarray(Image.fromarray((m*255).astype(np.uint8))
        .filter(ImageFilter.GaussianBlur(fpx)), dtype=np.float32)/255.

def draw_line(canvas, text, font_path, size, left, base, ink, ss=4):
    h, w = canvas.shape[:2]
    lay = Image.new("L", (w*ss, h*ss), 0)
    f = ImageFont.truetype(font_path, int(round(size*ss)))
    bb = f.getbbox(text)
    ImageDraw.Draw(lay).text((left*ss-bb[0], base*ss-bb[3]), text, font=f, fill=255)
    a = (np.asarray(lay.resize((w,h), Image.BOX), dtype=np.float32)/255.)[...,None]
    return canvas*(1-a) + np.asarray(ink, dtype=np.float32)*a
