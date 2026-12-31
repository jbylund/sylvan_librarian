"""Rebuild 30a #228: donor frame + donor artwork + re-rendered text, each region from its best source."""
import json, sys, numpy as np
from PIL import Image, ImageFilter, ImageFont, ImageDraw
sys.path.insert(0, "SCRATCHPAD")
from frame_template import rgb, lp, ps, fshift, edge_pos, H, W

COLOUR_CUT   = 40     # px-equivalent; below this we keep 30A's tone, above it we take donor structure
ART          = (117, 568, 40, 705)
FEATHER      = 6
BEL = "package/Beleren2016-Bold.ttf"
MPL = "fonts/mplantin.otf"

# frame structure to take from the donor: rules, bevels and borders -- never text interiors
FRAME_BANDS = [
    (  0,  36,   0, 745), (1004,1040,   0, 745),          # outer top / bottom
    ( 30, 1010,  0,  46), ( 30, 1010, 700, 745),          # outer left / right
    ( 34,  72,  36, 710),                                  # title bar top rule
    ( 96, 138,  36, 710),                                  # title bar bottom + art box top bevel
    (548, 602,  36, 710),                                  # art box bottom + type bar top
    (634, 672,  36, 710),                                  # type bar bottom + text box top bevel
    (934, 978,  36, 710),                                  # text box bottom bevel
    (138, 548,  36,  84), (138, 548, 662, 710),            # art box side bevels
    (672, 936,  36,  86), (672, 936, 660, 710),            # text box side bevels
]
# regions unique to 30A, or holding 30A-specific text: never take these from a donor
KEEP_30A = [
    (584, 634, 590, 710),      # "30TH EDITION" wordmark in the set-symbol slot
    (926, 980, 300, 448),      # holofoil stamp
    (946, 1020,  0, 745),      # collector line, set code, artist, copyright
]

def feather_mask(shape, boxes, keep, fpx=FEATHER):
    m = np.zeros(shape, dtype=np.float32)
    for y0,y1,x0,x1 in boxes: m[y0:y1, x0:x1] = 1.0
    for y0,y1,x0,x1 in keep:  m[y0:y1, x0:x1] = 0.0
    im = Image.fromarray((m*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(fpx))
    return np.asarray(im, dtype=np.float32)/255.

def transfer(target, donor, mask):
    """Structure from donor, colour and tone from target."""
    out = lp(target, COLOUR_CUT) + (donor - lp(donor, COLOUR_CUT))
    return target*(1-mask[...,None]) + out*mask[...,None]

def box1d(a,k,axis):
    pad=[(0,0)]*a.ndim; pad[axis]=(k//2,k//2)
    c=np.cumsum(np.pad(a,pad,mode="edge"),axis=axis)
    sl1=[slice(None)]*a.ndim; sl0=[slice(None)]*a.ndim
    sl1[axis]=slice(k,None); sl0[axis]=slice(0,-k)
    head=c[tuple(sl1)]-c[tuple(sl0)]
    first=np.take(c,[k-1],axis=axis)
    out=np.concatenate([first,head],axis=axis)
    idx=[slice(0,a.shape[i]) if i==axis else slice(None) for i in range(a.ndim)]
    return out[tuple(idx)]/k

def smooth(a,k=13,n=3):
    for _ in range(n): a=box1d(box1d(a,k,0),k,1)
    return a
