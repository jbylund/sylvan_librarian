"""Render MTG mana symbols: a coloured disc with a drop shadow and the mana-font glyph on it.

The font supplies only the inner glyph, so the disc is drawn. Colours and the glyph-to-disc ratio come
from the repo's own mana CSS (scripts/subset_mana_font.py): disc #beb9b2 generic, per-colour fills, glyph
#111, and `font-size: 0.95em` on a `border-radius: 1em` disc.
"""
import re, pathlib, numpy as np
from PIL import Image, ImageDraw, ImageFont

SP = "SCRATCHPAD"
MANA_TTF = f"{SP}/package/fonts/mana.ttf"
MANA_CSS = f"{SP}/package/css/mana.css"
GLYPH_EM   = 0.95      # from .ms-cost font-size
GLYPH_INK  = (17, 17, 17)
SHADOW     = (60, 55, 52)
SHADOW_OFF = (2, 2)    # px, down-right
SS         = 4         # supersample

DISC = {"w": (253,251,206), "u": (188,218,247), "b": (167,153,158),
        "r": (241,155,121), "g": (159,203,166), "c": (208,198,187),
        "generic": (190,185,178)}

def _codepoints():
    css = pathlib.Path(MANA_CSS).read_text()
    out = {}
    for m in re.finditer(r"\.ms-([a-z0-9\-]+)::before\s*\{[^}]*content:\s*['\"]\\([0-9a-fA-F]+)", css):
        out.setdefault(m.group(1), int(m.group(2), 16))
    return out
CODEPOINTS = _codepoints()

def symbol_glyph(sym):
    """'{3}' -> mana-font codepoint. Returns None if unmapped."""
    s = sym.strip("{}").lower()
    for key in (s, s.replace("/", ""), {"t": "tap", "q": "untap"}.get(s, s)):
        if key in CODEPOINTS: return CODEPOINTS[key]
    return None

def disc_colour(sym):
    s = sym.strip("{}").lower()
    if s in DISC: return DISC[s]
    if s.isdigit() or s in ("x", "y", "z"): return DISC["generic"]
    if "/" in s:                                   # hybrid: use the first half
        return DISC.get(s.split("/")[0], DISC["generic"])
    return DISC["generic"]

def draw_symbol(img, sym, cx, cy, diameter):
    """Composite one mana symbol centred on (cx, cy). img is float32 HxWx3, modified copy returned."""
    cp = symbol_glyph(sym)
    d = diameter
    pad = int(d*0.5) + 6
    size = int((d + 2*pad) * SS)
    lay = Image.new("L", (size, size), 0)      # alpha
    col = Image.new("RGB", (size, size), (0, 0, 0))
    dr_a, dr_c = ImageDraw.Draw(lay), ImageDraw.Draw(col)
    c = size/2
    r = d/2*SS
    # drop shadow, then the disc
    dr_a.ellipse([c-r+SHADOW_OFF[0]*SS, c-r+SHADOW_OFF[1]*SS, c+r+SHADOW_OFF[0]*SS, c+r+SHADOW_OFF[1]*SS], fill=150)
    dr_c.ellipse([c-r+SHADOW_OFF[0]*SS, c-r+SHADOW_OFF[1]*SS, c+r+SHADOW_OFF[0]*SS, c+r+SHADOW_OFF[1]*SS], fill=SHADOW)
    dr_a.ellipse([c-r, c-r, c+r, c+r], fill=255)
    dr_c.ellipse([c-r, c-r, c+r, c+r], fill=disc_colour(sym))
    if cp is not None:
        f = ImageFont.truetype(MANA_TTF, int(round(d*GLYPH_EM*SS)))
        ch = chr(cp); bb = f.getbbox(ch)
        gx = c - (bb[2]+bb[0])/2; gy = c - (bb[3]+bb[1])/2
        dr_a.text((gx, gy), ch, font=f, fill=255)
        dr_c.text((gx, gy), ch, font=f, fill=GLYPH_INK)
    n = int(d + 2*pad)
    a = np.asarray(lay.resize((n, n), Image.BOX), dtype=np.float32)[..., None]/255.
    rgb = np.asarray(col.resize((n, n), Image.BOX), dtype=np.float32)
    out = img.copy()
    y0 = int(round(cy - n/2)); x0 = int(round(cx - n/2))
    H, W = img.shape[:2]
    sy0, sx0 = max(0, y0), max(0, x0)
    sy1, sx1 = min(H, y0+n), min(W, x0+n)
    if sy1 <= sy0 or sx1 <= sx0: return out
    aa = a[sy0-y0:sy1-y0, sx0-x0:sx1-x0]; cc = rgb[sy0-y0:sy1-y0, sx0-x0:sx1-x0]
    out[sy0:sy1, sx0:sx1] = out[sy0:sy1, sx0:sx1]*(1-aa) + cc*aa
    return out

def parse_cost(cost):
    return re.findall(r"\{[^}]+\}", cost or "")
