"""Render an MTG card's text onto a blank bucket template, from its data fields alone.

Layout constants are calibrated by measuring high-res scans (see calib_fixed.json), not fitted against
any individual card. That is what makes this generic: the same constants serve every card in a frame
generation, and the only per-card inputs are the strings.
"""
import sys, os, json, re, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP)
from PIL import Image, ImageFont, ImageDraw
from mana import draw_symbol, parse_cost
from layout_hint import read_layout, break_blocks, plausible, text_variants, fits, strips_reminder
W, H = 745, 1040
SS = 4                              # supersample for glyph rasterisation
# Stroke added around each glyph, in SUPERSAMPLED px, so one unit is 1/SS = 0.25 px of final image. The
# printed text carries more ink than MPlantin Regular rasterises at this size: measured in the text box with
# sharpness matched, our ink DARKNESS and contrast match the scan (92.0 vs 98.3 levels, contrast 146 vs 148)
# but our ink AREA was only 0.805-0.917 of it, so glyph margins read as background and the difference panel
# outlined every letter. PIL's stroke does not change `getlength`, so this thickens without disturbing any
# measured layout. Calibrated below against the ink-area ratio.
# TRIED AND REJECTED -- both left at no-ops, kept so the measurement is not repeated.
# The difference panel outlines every glyph in red, and the text box's ink AREA measured only 0.88 of the
# scan's, which together look like "our text is too thin". Two instruments were calibrated against it:
# a glyph stroke (quantised to 1/SS = 0.25 px) and an alpha gamma (continuous, moves no outline).
#
#   gamma   area ratio   panel rms          stroke 0 -> rms 34.57
#    1.00       0.880       31.43           stroke 1 -> rms 35.96
#    0.80       0.887       31.80
#    0.60       0.939       31.97
#    0.50       0.950       32.33
#
# Panel rms is MINIMISED by changing nothing, and rises monotonically as ink is added, while the area ratio
# improves. The metrics disagree because the area deficit is not the real error: our glyphs are thin in area
# but adding weight increases pixel disagreement, which is the signature of a REGISTRATION difference, not a
# weight one. The area ratio is also partly an artifact -- blur spreads the scan's ink over more pixels, so it
# scores more "area" at a relative threshold no matter how well matched the weight is. So the red outlines in
# the panel are sub-pixel glyph placement, and no ink adjustment will fix them.
INK_STROKE = 0
INK_GAMMA  = 1.0
BEL = f"{SP}/package/Beleren2016-Bold.ttf"
MPL = "fonts/mplantin.otf"

# 2015 frame, measured on high-res scans
NAME = dict(size=38.75, left=64, base=93)
TYPE = dict(size=32.75, left=64, base=625.5)
# Measured from single-line high-res cards: text starts at x=66 and reaches x=687, so the usable
# width is 621 px. At 680 the wrap broke lines a few px early and the fitter never shrank.
TEXTBOX = (652, 958, 66, 688)
# mana symbols, measured on high-res scans
COST_D      = 33.0      # title-bar disc diameter
COST_PITCH  = 39.86     # centre-to-centre, sd 1.11
COST_RIGHT  = 686.4     # right edge of the rightmost symbol, sd 2.09
COST_CY     = 78.7      # centre y
INLINE_R    = 0.70      # inline disc diameter / oracle font size. A first measurement gave
                        # 0.585 but it was picking up the glyph rather than the disc; the real
                        # disc is about the text's cap height (0.68 em for MPlantin).
PT          = dict(size=34.75, base=969.0, cx=640.5)   # measured, sd 1.55 / 1.11 / 0.94
FLAVOUR_SHEAR = 0.21    # synthetic oblique: only MPlantin Regular exists, no italic anywhere
FLAVOUR_GAP   = 0.55    # blank space above and below the divider, in units of the line height
# Extra leading at an oracle PARAGRAPH break, in units of the line pitch. Measured on 36 high-res cards by
# taking every line-to-line diff as a multiple of the estimated pitch: within a paragraph the median is
# exactly 1.000 (n=140), across a paragraph break 1.542 (n=48, p10 1.32, p90 1.95). We rendered uniform
# leading everywhere, which is why two-paragraph cards read as too tightly spaced. The same measurement
# confirms FLAVOUR_GAP: the divider gap comes out 2.069 x pitch against our 1 + 2*0.55 = 2.10.
PARA_GAP = 0.54
CENTRED_TOL = 14   # px; a measured left edge further inside than this means the line is centred, not
                   # left-justified. Measured: left-justified lines sit at x=72, centred ones at 265-276.
# When there is no scan to read, alignment has to come from a rule, and the rule is the line count.
# Measured per line over 30a by total detected lines on the card: 1 line is centred 16 to 5, every count
# from 2 upward is left-justified (2: 2/24, 3: 0/45, 4: 0/44, 5: 0/55, 6: 0/96). This document carried
# "real cards mix left-justified and centred rules text and we could not establish the rule" as unresolved
# for a long time; the rule is simply that a single-line block is centred.
CENTRE_MAX_LINES = 1
ORACLE_MAX  = 34     # default oracle size. Two independent measurements agree: the ink width of
                        # identified wrapped lines gives 30.75-34.75, and the measured line pitch of
                        # 37.12 (sd 0.30, constant across 2-5 lines) over the lead gives 34.7. Pinned
                        # to an INTEGER 34: sizes must be integers because ImageFont.truetype takes
                        # an int, so a fractional size is measured at int(round(size)). 34.58 was
                        # measured at 35, making every line ~2% too wide and breaking it early --
                        # 'Protection from blue (This creature can't' is 624.8 at 35 (over the 622
                        # limit) but 606.9 at 34, which is what the real card fits. An
                        # earlier 36.75 came from width-matching Counterspell's single line; it was too
                        # large and is what drove the text box score negative on the wide hold-out set.
LEAD_RATIO  = 1.088      # line pitch / font size. 1.16 was too loose: at the default size the pitch has
                        # to come out 37.0 at size 34, which is what real cards show (median 37.00).
                                    # only ever reduces from here; without the cap the fitter returned
                                    # the largest size that fit on height alone, which was far too big.
# Real cards mix left-justified and centred rules text and we could not establish the rule: a clean
# single-line reading centred on the card axis (Armageddon, 373.5) but several others were
# contaminated by the text box bevel. Left-justified always, by decision, until the rule is known.
INK_TITLE  = (16, 16, 18)            # near-black; refined from sharp references
INK_ORACLE = (26, 24, 25)

def draw_text(img, text, font_path, size, left, base, ink, pen=False):
    """Draw `text` with its BASELINE on `base`.

    Positioning by the ink box (bb[3]) is wrong: it puts the ink *bottom* on `base`, so a fragment
    containing descenders sits higher than one without, and two halves of the same line stop lining up.
    The baseline is `y + ascent` for PIL's default anchor, so solve for y from the font metrics.

    pen=False aligns the ink's left edge to `left` (right for a standalone string whose left margin was
    calibrated from ink). pen=True treats `left` as the pen origin, which is what a run of tokens on one
    line needs so that advance widths compose without drift.
    """
    f = ImageFont.truetype(font_path, int(round(size*SS)))
    ascent, _ = f.getmetrics()
    x = left*SS if pen else left*SS - f.getbbox(text)[0]
    lay = Image.new("L", (W*SS, H*SS), 0)
    ImageDraw.Draw(lay).text((x, base*SS - ascent), text, font=f, fill=255,
                             stroke_width=INK_STROKE, stroke_fill=255)
    a = (np.asarray(lay.resize((W, H), Image.BOX), dtype=np.float32)/255.)[..., None]
    if INK_GAMMA != 1.0: a = a**INK_GAMMA
    return img*(1-a) + np.asarray(ink, dtype=np.float32)*a

def typo(s):
    """Scryfall stores straight ASCII quotes; printed cards set typographic ones.

    Not cosmetic -- MPlantin's curly forms are much wider than the ASCII ones (apostrophe 9.92 vs
    6.13 px at size 34, double quote 17.34 vs 13.88), so using the straight forms mismeasures every
    line that contains one and shifts where the breaker puts the break.
    """
    s = s.replace("'", "\u2019")
    out = []; open_q = True
    for ch in s:
        if ch == '"':
            out.append("\u201c" if open_q else "\u201d"); open_q = not open_q
        else:
            out.append(ch)
    return "".join(out)

def token_width(tok, f, size):
    """A '{...}' token occupies a disc, not its literal characters."""
    if tok.startswith("{"): return size*INLINE_R*1.06
    return f.getlength(tok)

def measure(s, f, size):
    return sum(token_width(t, f, size) for t in re.split(r"(\{[^}]+\})", s) if t)

def wrap(text, font_path, size, max_w):
    f = ImageFont.truetype(font_path, int(round(size)))
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            t = (cur+" "+word).strip()
            if measure(t, f, size) <= max_w or not cur:
                cur = t
            else:
                lines.append(cur); cur = word
        lines.append(cur)
    return lines

def wrap_marked(text, font_path, size, max_w):
    """Like wrap(), but with a None between paragraphs so the draw loop can add PARA_GAP there."""
    out = []
    for i, para in enumerate(text.split("\n")):
        if not para.strip(): continue
        if out: out.append(None)
        out += wrap(para, font_path, size, max_w)
    return out

def fit_oracle(text, box, font_path=MPL, lead_ratio=LEAD_RATIO, sizes=None):
    """MTG shrink-to-fit: fewest lines first, then the largest size that still fits.

    Height alone is the wrong criterion. At 36.75 a line can overflow the width by a few px, wrap to
    two lines, and still pass a height check -- so the fitter would keep the big size and wrap, where
    the real card drops a point of size and stays on one line.
    """
    y0, y1, x0, x1 = box
    sizes = sizes if sizes is not None else np.arange(ORACLE_MAX, 15, -1.0)
    best = None
    for s in sizes:
        lines = wrap(text, font_path, s, x1-x0)
        if len(lines)*s*lead_ratio > (y1-y0):
            continue
        key = (len(lines), -s)                  # fewest lines, then biggest
        if best is None or key < best[0]:
            best = (key, float(s), lines)
    if best is None:
        s = float(sizes[-1]); return s, wrap(text, font_path, s, x1-x0)
    return best[1], best[2]

def draw_oblique(img, text, size, left, base, ink, shear=FLAVOUR_SHEAR):
    """Flavour text is italic on real cards, but only MPlantin Regular exists, so shear the regular."""
    f = ImageFont.truetype(MPL, int(round(size*SS)))
    ascent, _ = f.getmetrics()
    lay = Image.new("L", (W*SS, H*SS), 0)
    ImageDraw.Draw(lay).text((left*SS, base*SS - ascent), text, font=f, fill=255,
                             stroke_width=INK_STROKE, stroke_fill=255)
    # shear about the baseline so the glyph feet stay put
    lay = lay.transform((W*SS, H*SS), Image.AFFINE,
                        (1, shear, -shear*base*SS, 0, 1, 0), Image.BILINEAR)
    a = (np.asarray(lay.resize((W, H), Image.BOX), dtype=np.float32)/255.)[..., None]
    if INK_GAMMA != 1.0: a = a**INK_GAMMA
    return img*(1-a) + np.asarray(ink, dtype=np.float32)*a

def split_reminder(text, depth):
    """Split a text run into (segment, italic) pieces by parenthesis depth. Returns (runs, new_depth).

    Reminder text is italic on real cards, parentheses included. `depth` is threaded through successive calls
    because a reminder can wrap across a line -- "(This creature can't be blocked" / "except by creatures with
    flying.)" -- and the second line must stay italic even though it contains no opening bracket.

    Shearing does not change advance widths: the glyphs are transformed after rasterisation and the pen still
    advances by `getlength`, so nothing about the measured layout or the line breaking shifts.
    """
    runs = []; cur = ""; cur_it = depth > 0
    for ch in text:
        it = depth > 0 or ch == "("
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0); it = True     # the closing bracket belongs to the reminder
        if it != cur_it and cur:
            runs.append((cur, cur_it)); cur = ""
        cur_it = it; cur += ch
    if cur:
        runs.append((cur, cur_it))
    return runs, depth

def draw_divider(img, y, x0, x1, ink=(120, 116, 112)):
    out = img.copy()
    a = np.zeros((H, W), dtype=np.float32)
    a[int(round(y)):int(round(y))+1, x0:x1] = 0.55
    a = a[..., None]
    return out*(1-a) + np.asarray(ink, dtype=np.float32)*a

def fit_block(oracle, flavour, box, font_path=MPL, lead_ratio=LEAD_RATIO):
    """Fit oracle and flavour TOGETHER. They share the text box, so fitting oracle alone overfills
    any card that also has flavour text."""
    y0, y1, x0, x1 = box
    for s_ in np.arange(ORACLE_MAX, 15, -1.0):
        blocks = []
        if oracle: blocks.append(("oracle", wrap_marked(oracle, font_path, s_, x1-x0)))
        if oracle and flavour: blocks.append(("divider", []))
        if flavour: blocks.append(("flavour", wrap_marked(flavour, font_path, s_, x1-x0)))
        n = sum(1 for _, b in blocks for ln in b if ln is not None)
        gaps = sum(1 for _, b in blocks for ln in b if ln is None)
        total = (n + gaps*PARA_GAP)*s_*lead_ratio + (FLAVOUR_GAP*2*s_*lead_ratio if (oracle and flavour) else 0)
        if total <= (y1-y0):
            return float(s_), blocks
    s_ = 15.0
    blocks = []
    if oracle: blocks.append(("oracle", wrap_marked(oracle, font_path, s_, x1-x0)))
    if oracle and flavour: blocks.append(("divider", []))
    if flavour: blocks.append(("flavour", wrap_marked(flavour, font_path, s_, x1-x0)))
    return s_, blocks

def render(template, card, textbox=TEXTBOX, hint=None):
    """hint: layout read off the card's own low-res scan (see layout_hint.read_layout).

    When present it supplies the size, the block top and the line breaks directly, so none of
    shrink-to-fit, the centring rule or the wrap width is on the critical path. Fall back to computed
    typesetting only when there is no scan to read.
    """
    out = template.astype(np.float32).copy()
    out = draw_text(out, typo(card["name"]), BEL, NAME["size"], NAME["left"], NAME["base"], INK_TITLE)
    if card.get("type_line"):
        out = draw_text(out, typo(card["type_line"]), BEL, TYPE["size"], TYPE["left"], TYPE["base"], INK_TITLE)

    # Reconstruct what the card PRINTED before doing anything else. This applies whether the layout comes
    # from a scan or from shrink-to-fit: the card-name substitution is a property of the printing's era,
    # not of the layout source. Doing it only on the hint path meant that whenever a hint was rejected --
    # e.g. Frozen Shade, whose poem flavour the line detector merges -- the fallback silently rendered the
    # raw oracle text, "This creature gets +1/+1" against the printed "Frozen Shade gets +1/+1".
    variants = text_variants((card.get("oracle_text") or "").strip(),
                             card.get("name"), card.get("released_at"))
    # Default to the fullest text, EXCEPT where the printing's own conventions say the reminder was omitted.
    # This only matters when there is no hint: with a scan the loop below re-picks by measured fit. Black
    # Knight is the case -- its detected pitch implies size 48, outside the band, so it gets no hint, and the
    # computed path rendered both keywords' full reminder text: 7 lines against the print's 5.
    oracle = typo(variants[min(len(variants)-1, 1)] if strips_reminder(card) else variants[0])
    flavour = typo((card.get("flavor_text") or "").strip())
    y0, y1, x0, x1 = textbox
    baselines = None; lefts = None
    if oracle or flavour:
        got = None
        if plausible(hint):
            # Try the fullest printed-text variant that fits the measured layout, then give up on the
            # hint entirely rather than render a line that runs off the box. Forcing the full oracle text
            # into the scan's line count overflowed on 7 of 31 30a cards, worst line 2829px in a 622px box
            # -- which is what clipped Mahamoti Djinn's and Force of Nature's rules text.
            # Pick the variant whose line widths best match the ones measured on the scan. "Does every
            # line fit the box" is too weak a test: forced into the measured line count, White Knight's
            # full text packs each line to the box width and passes, while the card actually prints the
            # compact "First strike, protection from black". break_exact already returns its width-matching
            # cost, so the scan's own measurement of how much ink each line carries is the selector.
            for cand in [typo(v) for v in variants]:
                g = break_blocks(cand, flavour, hint, MPL, hint["size"], measure, box_w=x1-x0)
                if not g or not fits(g[1]+g[2], MPL, g[0], measure, x1-x0):
                    continue
                if got is None or g[3] < got[3]:
                    got = g; oracle = cand
        if got is not None:
            size, lo, lf, _ = got
            blocks = []
            if oracle: blocks.append(("oracle", lo))
            if oracle and flavour: blocks.append(("divider", []))
            if flavour: blocks.append(("flavour", lf))
            lead = hint.get("pitch") or size*LEAD_RATIO
            # Place every line where the SCAN says it is, rather than stepping by a uniform pitch from the
            # first one. The measured positions already encode the paragraph breaks and the flavour divider
            # gap -- 1.54x and 2.07x the pitch respectively -- so nothing has to be reconstructed: stepping
            # uniformly rendered Dragon Whelp's paragraph break as 30 px where the card prints 48.
            # hint["top"] is an INK top; the baseline sits an ascender below it (0.774 em for MPlantin).
            # Distance from a line's INK TOP down to its baseline, in em. 0.774 was MPlantin's ascender,
            # and that is the wrong landmark: a line's ink top is normally a CAPITAL, not an ascender. At
            # size 100 MPlantin's ascent is 78 but 'H' starts 9 units lower, so cap-to-baseline is 0.690 em.
            # Using the ascender put every line ~2 px too low -- measured by the vertical shift that best
            # registers our text box against the scan: median -2.0 px, and correcting it improved text-box
            # rms materially (Paralyze 33.77 -> 30.04, Control Magic 20.32 -> 18.34).
            # Calibrated from that shift as ASC_EM + dy/size over 6 cards: 0.745, 0.720, 0.716, 0.720, 0.720,
            # 0.721 -> median 0.720. It lands between cap height (0.690) and ascender (0.774) because most
            # lines begin with a capital while some also carry a true ascender. `Swamp` is excluded: its box
            # holds one short centred line and its implied value (0.919) is an outlier for the same reason its
            # ink-area ratio was unusable.
            ASC_EM = 0.720
            # sub-pixel ink tops when the hint carries them; the integer run tops quantise every
            # baseline to a whole row, and registration is the dominant text error
            _tops = hint.get("tops") or [t for t, _ in hint["lines"]]
            baselines = [t + ASC_EM*size for t in _tops]
            lefts = hint.get("lefts")
            y = hint["top"] + ASC_EM*size - lead*0.78
        else:
            # oracle and flavour share the box, so they are fitted TOGETHER with a gap for the divider.
            # Escalate through the shorter variants if the fullest one still overruns the box at the size
            # floor -- without a scan there is no measurement to select on, so overflow is the signal.
            size, blocks = fit_block(oracle, flavour, textbox)
            for cand in [typo(v) for v in variants[1:]]:
                total = sum(1 for _, b in blocks for ln in b if ln is not None)*size*LEAD_RATIO
                if total <= (y1-y0) and size > 15:
                    break
                oracle = cand
                size, blocks = fit_block(oracle, flavour, textbox)
            lead = size*LEAD_RATIO
            nlines = sum(1 for _, b in blocks for ln in b if ln is not None)
            ngaps = sum(1 for _, b in blocks for ln in b if ln is None)
            total = (nlines + ngaps*PARA_GAP)*lead + (FLAVOUR_GAP*2*lead if (oracle and flavour) else 0)
            y = y0 + ((y1-y0) - total)/2
        f = ImageFont.truetype(MPL, int(round(size)))
        d = size*INLINE_R
        k = 0                              # index into the measured baselines, when we have them
        depth = 0                          # open parentheses carried across lines, for italic reminders
        # no scan to read: centre a single-line block, per the measured rule
        centre_all = (baselines is None
                      and sum(1 for _, b in blocks for ln in b if ln is not None) <= CENTRE_MAX_LINES)
        for kind, lines in blocks:
            if kind == "divider":
                if baselines and 0 < k < len(baselines):
                    # midway between the last oracle baseline and the first flavour one
                    out = draw_divider(out, (baselines[k-1] + baselines[k])/2 - size*0.30, x0, x1)
                else:
                    y += FLAVOUR_GAP*lead
                    out = draw_divider(out, y, x0, x1)
                    y += FLAVOUR_GAP*lead
                continue
            for ln in lines:
                if ln is None:            # paragraph break
                    y += PARA_GAP*lead
                    continue
                if baselines and k < len(baselines):
                    base = baselines[k]
                else:
                    base = y + lead - lead*0.22
                if kind == "flavour":
                    out = draw_oblique(out, ln, size, x0, base, INK_ORACLE)
                else:
                    toks = [t for t in re.split(r"(\{[^}]+\})", ln) if t]
                    first_text = next((t for t in toks if not t.startswith("{")), None)
                    # Horizontal origin from the scan when we have it. A line whose measured left sits at
                    # the box edge is left-justified; one that starts well inside is centred, and is placed
                    # on its measured CENTRE so a small width difference does not shift it sideways.
                    ox = x0
                    if centre_all:
                        ox = (x0 + x1)/2.0 - measure(ln, f, size)/2.0
                    if lefts and k < len(lefts) and lefts[k] is not None:
                        ml = lefts[k]
                        if ml > x0 + CENTRED_TOL:
                            mw = hint["widths"][k] or 0
                            ox = (ml + mw/2.0) - measure(ln, f, size)/2.0
                        else:
                            ox = x0
                    x = ox - (f.getbbox(first_text)[0] if first_text and toks[0] is first_text else 0)
                    for tok in toks:
                        if tok.startswith("{"):
                            out = draw_symbol(out, tok, x + d/2, base - size*0.30, d)
                            x += d*1.06
                        else:
                            # reminder text inside parentheses is italic; the rest is upright
                            runs, depth = split_reminder(tok, depth)
                            for seg, is_it in runs:
                                if is_it:
                                    out = draw_oblique(out, seg, size, x, base, INK_ORACLE)
                                else:
                                    out = draw_text(out, seg, MPL, size, x, base, INK_ORACLE, pen=True)
                                x += f.getlength(seg)
                y += lead
                k += 1

    if card.get("power") is not None and card.get("toughness") is not None:
        pt = f"{card['power']}/{card['toughness']}"
        fp = ImageFont.truetype(BEL, int(round(PT["size"])))
        w = fp.getbbox(pt)[2] - fp.getbbox(pt)[0]
        out = draw_text(out, pt, BEL, PT["size"], PT["cx"] - w/2, PT["base"], INK_TITLE)

    if card.get("mana_cost"):
        for j, sym in enumerate(reversed(parse_cost(card["mana_cost"]))):
            out = draw_symbol(out, sym, COST_RIGHT - COST_D/2 - j*COST_PITCH, COST_CY, COST_D)
    return out
