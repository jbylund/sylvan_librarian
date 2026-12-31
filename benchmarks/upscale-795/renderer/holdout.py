"""Hold-out test: rebuild a card that already HAS a high-res scan, and score against it.

The target is excluded from its own bucket's donor pool, so the template cannot contain it. The art
window is excluded from scoring -- artwork comes from a different mechanism. What this measures is
exactly what a placeholder needs: frame fidelity and text-layout fidelity, against real ground truth.
"""
import sys, os, json, subprocess, time, pathlib, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP); os.chdir(SP)
from PIL import Image, ImageFont, ImageDraw
from frame_template import rgb, ps, fshift, H, W
import build_templates as B
from rebuild2 import align_to, BEL, MPL

CDN = "https://d1hot9ps2xugbc.cloudfront.net"
ART = (118, 575, 58, 685)
# scoring regions, art window deliberately absent
REGIONS = {"title bar":   (52, 104,  52, 698),
           "type bar":    (588, 639, 52, 697),
           "text box":    (646, 966, 49, 689),
           "outer frame": (0, 1040, 0, 745)}

def fetch(c):
    p = pathlib.Path("holdout"); p.mkdir(exist_ok=True)
    f = p / f"{c['set']}_{c['collector_number'].replace('/','-')}.webp"
    if not f.exists():
        r = subprocess.run(["curl","-sf","-o",str(f),
            f"{CDN}/img/{c['set']}/{c['collector_number']}/1/745.webp"], capture_output=True)
        if r.returncode != 0: return None
        time.sleep(0.11)
    return str(f)

def template_excluding(bucket, exclude_key, depth=40):
    """Bucket template built without the target card."""
    donors = B.fetch_bucket(tuple(bucket), f"bk_holdout_{'_'.join(map(str,bucket[3:]))}", depth=depth+4)
    donors = [d for d in donors if (d["set"], d["cn"]) != exclude_key][:depth]
    st = B.aligned_stack([d["path"] for d in donors])
    blank = np.median(st, 0).astype(np.float32)
    for g in B.BARS_2015.values():
        blank, _ = B.fill_bar(blank, **g)
    return blank, len(donors)

def score(a, b, mask=None):
    d = (a.astype(np.float64) - b.astype(np.float64))
    if mask is not None: d = d[mask]
    mse = (d**2).mean()
    return 10*np.log10(255**2/max(mse, 1e-9)), float(np.abs(d).mean())

def region_mask(y0, y1, x0, x1, drop_art=True):
    m = np.zeros((H, W), bool); m[y0:y1, x0:x1] = True
    if drop_art:
        ay0, ay1, ax0, ax1 = ART
        m[ay0:ay1, ax0:ax1] = False
    return m
