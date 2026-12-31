"""Calibrate MTG layout constants by measuring high-res scans, whose ink extents are unambiguous."""
import sys, os, json, subprocess, time, pathlib, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP); os.chdir(SP)
from PIL import Image, ImageFont, ImageFilter
CDN = "https://d1hot9ps2xugbc.cloudfront.net"
BEL = f"{SP}/package/Beleren2016-Bold.ttf"
MPL = "fonts/mplantin.otf"
W, H = 745, 1040

def cdn(c, cache="calib_imgs"):
    p = pathlib.Path(cache); p.mkdir(exist_ok=True)
    f = p / f"{c['set']}_{c['collector_number'].replace('/','-')}.webp"
    if not f.exists():
        r = subprocess.run(["curl","-sf","-o",str(f),
            f"{CDN}/img/{c['set']}/{c['collector_number']}/1/745.webp"], capture_output=True)
        if r.returncode != 0 or f.stat().st_size < 5000: f.unlink(missing_ok=True); return None
        time.sleep(0.09)
    return np.asarray(Image.open(f).convert("RGB").resize((W,H), Image.LANCZOS), dtype=np.float32)

def ink_box(img, y0, y1, x0, x1, frac=0.45):
    """Bounding box of dark ink in a region of a SHARP scan."""
    r = img[y0:y1, x0:x1].mean(2)
    bg = np.percentile(r, 92)
    d = np.clip(bg - r, 0, None)
    if d.max() < 12: return None
    m = d > frac*d.max()
    ys, xs = np.where(m)
    return (y0+int(ys.min()), y0+int(ys.max()), x0+int(xs.min()), x0+int(xs.max()))

def size_for_width(text, font_path, width, lo=8, hi=60):
    """Font size whose rendered ink width matches `width`."""
    best = None
    for s in np.arange(lo, hi, 0.25):
        f = ImageFont.truetype(font_path, int(round(s)))
        bb = f.getbbox(text)
        w = bb[2]-bb[0]
        if best is None or abs(w-width) < best[0]: best = (abs(w-width), float(s), w)
    return best[1], best[2]
