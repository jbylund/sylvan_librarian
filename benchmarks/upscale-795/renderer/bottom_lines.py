"""Repaint the card's bottom lines: collector number, set/language, artist, copyright.

The donor merge cannot supply these -- forty donors have forty different collector numbers and artists, so
the median leaves a garbled ghost ("R 0J38" where the card reads "R 0064"). At 3x it is the most
objectionable thing left in the frame.

This is the one region where a FLAT fill is exactly right: the strip is uniform border colour with no
texture to preserve, so masking it off and repainting loses nothing. Text is drawn in the inverse of the
border colour -- light on a black border, dark on a white one.

Layout measured on 48 30a cards (row/segment detection with the holo stamp and P/T box columns masked out,
since both are light-on-dark and are not text):

    row 0   y 973-987 (h 15)   left x 47   "<rarity letter>  <collector, zero-padded to 4>"
    row 1   y 991-1006 (h 16)  left x 48   "<SET> - <LANG>"  then a brush glyph, then the artist
    copyright                  right, ending x ~692

The copyright's row is NOT fixed: it sits on row 0 for 32 of 48 cards and row 1 for the other 16, so it is
read per card off the scan rather than assumed.
"""
import re
import numpy as np
from PIL import Image, ImageFont, ImageDraw

W, H = 745, 1040
SS = 4                        # supersample, as elsewhere in the renderer

STRIP   = (970, 1012, 30, 715)   # inside the frame; below 1011 is the card's own outer border
STAMP_X = (330, 414)             # holo stamp: light on dark, not text
PT_X    = (575, 710)             # P/T box column range, likewise

ROW0_BASE = 986.0     # baselines, from the measured row extents
ROW1_BASE = 1005.0
LEFT_X    = 47
RIGHT_X   = 697       # right edge the copyright's ink reaches, measured (x 444-697, width 258)
SIZE0     = 15.5      # row 0 cap height ~15 px
SIZE_COPY = 18.5      # the copyright is larger than the collector line: 258 px wide, which Beleren needs
                      # ~18.5 to reach
SIZE1     = 16.5
GAP_LETTER = 26       # px between the rarity letter and the collector number, measured
BRUSH_GAP  = 10       # px around the brush glyph

BEL = None            # set by the caller; the collector line is a gothic, Beleren is the closest we have

# The brush before the artist name is not in Beleren or MPlantin, but mana-font carries it as
# `artist-brush` (and `artist-nib`). Same font already used for the mana symbols.
# mana-font offers both `artist-brush` (a thin pencil) and `artist-nib` (a chunky angled nib). The nib is
# the shape 30a prints -- see brush-glyph-compare.png.
BRUSH_KEY  = "artist-nib"
BRUSH_SIZE = 0.95     # multiple of the row's text size; the printed brush is a little taller than the caps


def border_colour(scan, strip=STRIP):
    """The strip's flat background. Text is light on dark (or dark on light), so take the mode side."""
    y0, y1, x0, x1 = strip
    v = scan[y0:y1, x0:x1].reshape(-1, 3)
    lum = v.mean(1)
    # whichever side of the midpoint holds most pixels is the background
    mid = (lum.min() + lum.max())/2
    side = lum < mid if (lum < mid).sum() > (lum >= mid).sum() else lum >= mid
    return np.median(v[side], axis=0)


def ink_colour(bg):
    """Inverse of the border, kept off pure white/black so it reads like print rather than a UI element."""
    return np.array([235., 235., 232.]) if bg.mean() < 128 else np.array([20., 20., 22.])


def copyright_row(card):
    """Row 1 when the card has a P/T box, else row 0. Deterministic, not read off the scan.

    The copyright's ink reaches x=697 at y 974-987, which overlaps the P/T box (933-983, x 581-704), so on
    a creature the line has to drop to the lower row to clear it. That is the whole explanation for the
    32/16 split observed across 48 cards -- 32 non-creatures on row 0, 16 creatures on row 1 -- which an
    earlier version read per card off the scan as if it were arbitrary.
    """
    return 1 if "Creature" in (card.get("type_line") or "") else 0


def rarity_letter(card):
    """30a prints L for basic lands, otherwise the rarity's initial."""
    if "Basic Land" in (card.get("type_line") or ""):
        return "L"
    return {"mythic": "M", "special": "S", "bonus": "B"}.get(
        card.get("rarity"), (card.get("rarity") or "c")[0]).upper()


def collector_text(card):
    n = re.sub(r"\D", "", card.get("collector_number") or "") or "0"
    return f"{int(n):04d}"


def set_lang_text(card):
    return f"{(card.get('set') or '').upper()} • {(card.get('lang') or 'en').upper()}"


def copyright_text(card):
    year = (card.get("released_at") or "")[:4] or ""
    return f"™ & © {year} Wizards of the Coast".strip()


def _draw(img, text, font_path, size, x, base, ink, right=False):
    """Draw with the BASELINE on `base`; right=True right-aligns the ink to x."""
    if not text:
        return img
    f = ImageFont.truetype(font_path, int(round(size*SS)))
    ascent, _ = f.getmetrics()
    lay = Image.new("L", (W*SS, H*SS), 0)
    d = ImageDraw.Draw(lay)
    px = x*SS - (f.getlength(text) if right else f.getbbox(text)[0])
    d.text((px, base*SS - ascent), text, font=f, fill=255)
    a = (np.asarray(lay.resize((W, H), Image.BOX), dtype=np.float32)/255.)[..., None]
    return img*(1-a) + np.asarray(ink, dtype=np.float32)*a


def _draw_brush(img, x, base, size, ink, key=BRUSH_KEY):
    """The artist brush, from mana-font. Returns the image and the glyph's advance in px."""
    import mana
    cp = mana.CODEPOINTS.get(key)
    if cp is None:
        return img, 0.0
    f = ImageFont.truetype(mana.MANA_TTF, int(round(size*SS)))
    ch = chr(cp)
    lay = Image.new("L", (W*SS, H*SS), 0)
    ImageDraw.Draw(lay).text((x*SS, base*SS - f.getmetrics()[0]), ch, font=f, fill=255)
    a = (np.asarray(lay.resize((W, H), Image.BOX), dtype=np.float32)/255.)[..., None]
    return img*(1-a) + np.asarray(ink, dtype=np.float32)*a, f.getlength(ch)/SS

def has_stamp(card):
    return card.get("rarity") in ("rare", "mythic", "special", "bonus")

def has_pt(card):
    return "Creature" in (card.get("type_line") or "")

def paint(template, scan, card, font_path, strip=STRIP):
    """Mask the strip with the border colour, then repaint the lines in its inverse."""
    import regions as R
    y0, y1, x0, x1 = strip
    out = template.astype(np.float32).copy()
    bg = border_colour(scan, strip)
    m = R.mask(R.bottom_strip(has_pt(card), has_stamp(card)), inset=False)
    sub = out[y0:y1, x0:x1]
    sub[m[:sub.shape[0], :sub.shape[1]]] = bg
    out[y0:y1, x0:x1] = sub
    ink = ink_colour(bg)

    letter, num = rarity_letter(card), collector_text(card)
    out = _draw(out, letter, font_path, SIZE0, LEFT_X, ROW0_BASE, ink)
    out = _draw(out, num, font_path, SIZE0, LEFT_X + GAP_LETTER, ROW0_BASE, ink)

    sl = set_lang_text(card)
    out = _draw(out, sl, font_path, SIZE1, LEFT_X + 1, ROW1_BASE, ink)
    f = ImageFont.truetype(font_path, int(round(SIZE1*SS)))
    bx = LEFT_X + 1 + f.getlength(sl)/SS + BRUSH_GAP
    out, bw_ = _draw_brush(out, bx, ROW1_BASE, SIZE1*BRUSH_SIZE, ink)
    art = (card.get("artist") or "").upper()
    out = _draw(out, art, font_path, SIZE1, bx + bw_ + BRUSH_GAP, ROW1_BASE, ink)

    base = ROW0_BASE if copyright_row(card) == 0 else ROW1_BASE
    out = _draw(out, copyright_text(card), font_path, SIZE_COPY, RIGHT_X, base, ink, right=True)
    return out
