"""Read the oracle block's layout off the low-res scan instead of deriving it.

For a low-res scan we do not have to replicate WotC's typesetting: the scan already tells us the line
count, the pitch (hence the size), the block position, the oracle/flavour split and each line's ink
extent (hence the breaks).
"""
import sys, re, numpy as np
SP = "SCRATCHPAD"
sys.path.insert(0, SP)
from lines import find_lines, raw_runs, subpixel_tops

EXT_X = (72, 680)      # inside the text box bevel; wider windows saturate on the bevel
EXT_DD = 18            # levels below the row background that count as ink
PITCH_TOL = 0.15       # diffs within this of the smallest are all "one line apart"
MIN_PITCH = 22         # below this a "line" is really half of a split one

def line_extents(img, ls, x0=EXT_X[0], x1=EXT_X[1], dd=EXT_DD):
    """Ink extent of each line, thresholded against the WHOLE BOX's levels, not each row's own.

    A per-row threshold fails on a row that holds little ink: with no glyphs to set the scale, the row's own
    95th percentile sits in the box texture and an 18-level cut catches that texture right across the box.
    `Serra Angel`'s first line is "Flying, vigilance", about 234 px, and measured **607** on the low-res
    input -- a full-width bogus target fed straight to the breaker. Calibrating on the box gives every row
    the same, glyph-derived scale.
    """
    if not ls: return []
    y0 = ls[0][0]; y1 = ls[-1][1] + 1
    box = img[y0:y1, x0:x1].mean(2)
    bg = np.percentile(box, 92)
    ink = np.percentile(box, 0.5)
    cut = dd if (bg - ink) < 25 else max(dd, 0.45*(bg - ink))
    out = []
    for a, b in ls:
        r = img[a:b+1, x0:x1].mean(2)
        cols = np.where(((bg - r) > cut).any(0))[0]
        out.append((x0+int(cols.min()), x0+int(cols.max())) if len(cols) else None)
    return out

def estimate_pitch(ls):
    """Pitch from the CONSECUTIVE-line diffs only.

    median(diff(tops)) is wrong: a paragraph gap or the flavour divider only ever makes a diff
    bigger, so on a card with few lines and one divider the median lands between the two clusters --
    Mystic Gate read 45 where the true pitch is 37, which put size at 41 instead of 34. The smallest
    diffs are the genuinely adjacent lines, so take the cluster around the minimum.
    """
    if len(ls) < 2: return None
    d = np.diff([a for a, _ in ls])
    d = d[d >= MIN_PITCH]
    if not len(d): return None
    return float(np.median(d[d <= d.min()*(1+PITCH_TOL)]))

PARA_FACTOR = 1.25   # a line-to-line diff beyond this many pitches is a paragraph break, not a line break.
                     # Measured on 36 high-res cards: within a paragraph the diff is 1.000 pitch (p90 1.117),
                     # across a paragraph break 1.542 (p10 1.321). 1.25 sits in the empty band between them.

def para_groups(ls, pitch, upto=None, nparas=None):
    """Split measured line indices into paragraphs.

    When the paragraph COUNT is known -- and it always is, being the number of newlines in the oracle text --
    the k-1 largest diffs are the breaks, and no pitch is needed to classify them. That matters because on a
    card whose every paragraph is one line there are no line-pitch diffs at all: Control Magic's single diff
    of 50 px is a paragraph gap, and reading it as a pitch gave size 46, out of band, so the whole hint was
    thrown away. Falling back to a pitch threshold only when the count is unknown.
    """
    upto = len(ls) if upto is None else upto
    if upto <= 0: return []
    if nparas and nparas > 1 and upto > 1:
        diffs = sorted(((ls[i][0] - ls[i-1][0], i) for i in range(1, upto)), reverse=True)
        breaks = {i for _, i in diffs[:min(nparas, upto) - 1]}
    else:
        breaks = {i for i in range(1, upto)
                  if pitch and (ls[i][0] - ls[i-1][0]) > PARA_FACTOR*pitch}
    groups = [[0]]
    for i in range(1, upto):
        (groups.append([i]) if i in breaks else groups[-1].append(i))
    return groups

def pitch_from(ls, upto=None, nparas=None, divider=None):
    """Line pitch from the diffs that are NOT breaks of any kind.

    Three kinds of gap are larger than a line pitch and all three are KNOWN in advance rather than having to
    be inferred: a paragraph break (there are nparas-1 of them), the oracle/flavour divider (at `divider`),
    and the card's end. Averaging any of them into the pitch inflates it. The divider was the bigger culprit:
    on a card with one oracle line and two flavour lines every diff was a gap, the pitch came out over 40,
    the derived size exceeded the plausible band, and the whole hint was discarded -- which is why Lightning
    Bolt, Black Knight and the Plains printings reported "no hint" despite clean line detection.

    So the oracle's lines and the flavour's are measured as separate runs and only within-paragraph diffs
    count.
    """
    upto = len(ls) if upto is None else upto
    if upto < 2: return None
    cut = upto if divider is None else min(divider, upto)
    inner = []
    for lo, hi, np_ in ((0, cut, nparas), (cut, upto, None)):
        if hi - lo < 2: continue
        seg = ls[lo:hi]
        grp = para_groups(seg, None, hi - lo, np_)
        inner += [seg[i][0] - seg[i-1][0] for g in grp for i in g[1:]]
    inner = [d for d in inner if d >= MIN_PITCH]
    return float(np.median(inner)) if inner else None

def split_at_divider(ls, has_oracle, has_flavour):
    """Index of the first flavour line. The divider gap is the largest gap in the block."""
    if not (has_oracle and has_flavour) or len(ls) < 2:
        return len(ls) if has_oracle else 0
    gaps = [ls[i+1][0] - ls[i][1] for i in range(len(ls)-1)]
    return int(np.argmax(gaps)) + 1

def read_layout(img, lead_ratio, has_oracle=True, has_flavour=False, oracle=None):
    """Layout hint from a scan, low-res or not. None only if no text block is found at all.

    The pitch is no longer required. Baselines come from the measured line tops, horizontal placement from
    the measured left edges, paragraph grouping from the oracle's own newline count, and the size from
    matching the measured ink widths. The pitch is only a starting guess for that size search, so a card
    whose every paragraph is a single line -- which has no line-pitch diff to measure -- still gets a hint.
    """
    ls = find_lines(img)
    if not ls: return None
    nparas = len([p for p in (oracle or "").split("\n") if p.strip()]) or None
    k = split_at_divider(ls, has_oracle, has_flavour)
    # pitch from the UNSPLIT runs: splitting a merged run creates diffs smaller than the true pitch.
    raw = raw_runs(img)
    kr = split_at_divider(raw, has_oracle, has_flavour) if len(raw) == len(ls) else None
    pitch = pitch_from(raw, None, nparas, kr) or pitch_from(ls, None, nparas, k)
    ext = line_extents(img, ls)
    size = int(round(pitch/lead_ratio)) if pitch else None
    return dict(n=len(ls), lines=ls, tops=subpixel_tops(img, ls), top=ls[0][0], bottom=ls[-1][1], pitch=pitch,
                size=size, nparas=nparas,
                n_oracle=split_at_divider(ls, has_oracle, has_flavour),
                widths=[(e[1]-e[0]) if e else None for e in ext],
                # Each line's measured ink extent, so horizontal placement needs no alignment RULE.
                # Real cards mix left-justified and centred rules text and this document long carried the
                # question as unresolved: measured over the hold-out set, cards with 4+ lines sit at left
                # x=72 while 3-line cards sit at left 276 with their centre on the box axis. 30a's Sol Ring
                # and Swamp are both centred. Since the scan gives the left edge directly, per line, the
                # rule does not have to be inferred at all.
                lefts=[e[0] if e else None for e in ext])

SIZE_OK = (24, 42)  # plausible oracle text sizes. The ceiling was 38, calibrated on MULTI-LINE oracle text,
                    # which is the wrong evidence for a one-line block: a single centred reminder line sets
                    # larger than any wrapped paragraph does. Raising it to 42 was tested on output rather
                    # than on hint counts -- Pearled Unicorn 0.871 -> 1.029, Lightning Bolt 0.887 -> 0.980,
                    # Rod of Ruin 0.895 -> 0.973, and Frozen Shade renders identically (1.052, 6 lines) -- so
                    # 3 cards improve and none regress. An earlier note here rejected the change as "+3 of
                    # 297, within noise"; that counted cards moving between the no-hint and no-break LABELS,
                    # which says nothing about the image. Frozen Shade moves label and renders the same.
# 0: take the size from the pitch and do not search. Fitting the size to the measured ink widths
# instead scored WORSE (+0.26 dB vs +0.33, better on 21/36 vs 24/36) because that objective is
# degenerate -- a smaller size narrows every candidate line, so the breaker packs more words per line
# and reports a lower width error. The pitch measures the size directly and cannot be gamed that way.
# Search the size around the pitch-derived value and let the WIDTH MATCH pick it.
#
# This was tried before and rejected as degenerate -- a smaller size let the breaker pack more words per
# line and report the same error, so nothing pinned the scale. Paragraph-aware breaking changes that: each
# paragraph must occupy exactly the number of lines the scan measured for it, so a size that is too small
# leaves every line short of its measured target and a size that is too large overflows the box. The
# optimum is now identifiable, which is what the pitch alone could not give: measured per-line ink width,
# ours over the print's, was 0.898 on Dragon Whelp with wording that already matched.
SIZE_SEARCH = 8

def plausible(hint):
    """A hint is only usable if its size lands in the range real rules text occupies.

    Basic lands are the failure case: their only "oracle text" is a parenthetical reminder, and the
    detector locks onto the big watermark mana symbol instead, giving size 45 where every genuine
    card in the hold-out set reads 27-35.
    """
    if not hint: return False
    if hint.get("size") is None: return True     # no pitch to derive it from; width matching will
    return SIZE_OK[0] <= hint["size"] <= SIZE_OK[1]

def break_exact(text, widths, font, size, measure, box_w=None, with_cost=False):
    """Break `text` into EXACTLY len(widths) lines, minimising total squared width error.

    The greedy version could not hit a line count at all: it walked the widths picking the locally
    best word count for each, so an early overshoot was never recovered and whatever was left over
    went onto an extra final line. That fired on 13 of 13 cards -- every render came out one line
    long. A line count is a global constraint, so it needs a global fit.

    Returns None when the text cannot fill that many lines (fewer words than lines).
    """
    words = text.split()
    k = len(widths)
    if k == 0 or len(words) < k: return None
    n = len(words)
    cache = {}
    def w_of(i, j):
        if (i, j) not in cache:
            cache[(i, j)] = measure(" ".join(words[i:j]), font, size)
        return cache[(i, j)]
    def cost(i, j, slot):
        w = w_of(i, j)
        # Overflow is FORBIDDEN, not penalised. As a soft 40x penalty it could still be outweighed by the
        # width-match term: with a measured target of 607 px on a 622 px box, adding a word jumps from 570
        # to ~640, and 640 is the closer match, so the DP chose it. A post-hoc reject then threw the whole
        # layout away for a 2% overrun -- which is why every text variant was being rejected on cards like
        # White Knight and the renderer silently fell back to the computed layout and the raw oracle text.
        if box_w and w > box_w:
            return float("inf")
        t = widths[slot]
        return 0.0 if t is None else (w - t)**2
    INF = float("inf")
    D = [[INF]*(n+1) for _ in range(k+1)]   # D[t][j]: best cost for first j words on t lines
    B = [[0]*(n+1) for _ in range(k+1)]
    D[0][0] = 0.0
    for t in range(1, k+1):
        for j in range(t, n - (k-t) + 1):
            best = INF; arg = j-1
            for i in range(t-1, j):
                if D[t-1][i] == INF: continue
                c = D[t-1][i] + cost(i, j, t-1)
                if c < best: best, arg = c, i
            D[t][j], B[t][j] = best, arg
    if D[k][n] == INF: return None
    out = []; j = n
    for t in range(k, 0, -1):
        i = B[t][j]; out.append(" ".join(words[i:j])); j = i
    return (out[::-1], D[k][n]) if with_cost else out[::-1]

REMINDER = re.compile(r"\s*\([^)]*\)")
OVERFLOW_SLACK = 1.01   # a line may exceed the box by this much before the layout is rejected

# "this <type>" covers more than the card types: Aura, Equipment, Vehicle and the rest are subtypes that
# oracle text refers to the same way. Paralyze prints "When Paralyze enters the battlefield" against an
# oracle "When this Aura enters", and missing "Aura" left the substitution unapplied -- which also made our
# line wrap early, because the text was 15 characters shorter than the print's.
SELF_REF = re.compile(r"\bthis (?:creature|artifact|land|enchantment|permanent|spell|Aura|Equipment"
                      r"|Vehicle|Saga|Room|token|planeswalker|battle)\b",
                      re.IGNORECASE)   # oracle capitalises it at sentence start

# WotC shortened "enters the battlefield" to "enters" with Bloomburrow, 2024-08-02. Every printing before
# that spells it out, so this is decided by date for the same reason the card-name substitution is: both
# readings fit any measured layout, so fitting cannot choose between them.
ENTERS_ERA = "2024-08-02"
ENTERS = re.compile(r"\benters\b(?! the battlefield)")
KEYWORDISH = re.compile(r"^[A-Z][A-Za-z' -]{1,28}$")   # a bare keyword line: no punctuation, no cost

def _join_keywords(text):
    """Old cards printed multiple keywords comma-joined on one line.

    "First strike\nProtection from black" prints as "First strike, protection from black" -- which is what
    30a's White Knight shows, against two full keyword paragraphs in `oracle_text`.
    """
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    kw = []
    while paras and KEYWORDISH.match(paras[0]):
        kw.append(paras.pop(0))
    if len(kw) < 2:
        return text
    head = kw[0] + "".join(", " + k[0].lower() + k[1:] for k in kw[1:])
    return "\n".join([head] + paras)

# WotC moved from naming the card to saying "this creature" in 2023. Every printing before that shows
# its own name, so the substitution is decided by the printing's date, NOT by which variant fits: on
# 30a (released 2022-11-28) both the self-referential and the named text fit the measured layout, so a
# fits-first rule silently kept the wrong one. 822 of the 5689 low-res 2015 printings need it.
SELF_REF_ERA = "2023-01-01"

# Whether a printing carries its keyword reminder text, from the 190 cards where Scryfall has a real
# `printed_text` AND the oracle has a parenthetical. Fraction that STRIP it:
#
#     promo         24/24  100%      expansion  mythic   15/16   94%
#     masterpiece   68/70   97%      expansion  rare      2/9    22%
#     box           19/48   40%      expansion  uncommon  2/10   20%
#     expansion     19/41   46%      expansion  common    0/6     0%
#
# Two separable axes: premium product types strip almost always, and within an ordinary set the effect is
# rarity-graded but only really bites at MYTHIC -- rare behaves like uncommon (22% vs 20%), not like mythic.
#
# This prior is used ONLY on the computed path. Where a scan exists the fit decides per card and is strictly
# better: on 30a it drops the cost from 59289 to 31 on Wall of Brambles where stripping is right, and it
# correctly keeps the full text on Forest and Timetwister, whose parentheticals ARE printed and which a
# blanket rule would wrongly strip.
STRIP_SET_TYPES = {"promo", "masterpiece", "memorabilia"}
STRIP_RARITIES  = {"mythic"}

def strips_reminder(card):
    """Prior on whether this printing omitted its keyword reminder text. Computed path only."""
    return (card.get("set_type") in STRIP_SET_TYPES) or (card.get("rarity") in STRIP_RARITIES)

def text_variants(oracle, name=None, released_at=None):
    """Candidate printed texts, most complete first.

    `oracle_text` is not what a card printed. On old-card reprints the gap is large: 30a's Mahamoti Djinn
    prints "Flying" where oracle says "Flying (This creature can't be blocked except by creatures with
    flying or reach.)". Scryfall's bulk data carries `printed_text` for 0 of 297 30a cards and 29 of 5689
    low-res 2015 printings, so it has to be reconstructed.

    Reminder text and keyword joining are chosen by what FITS the measured layout, because that genuinely
    varies per card and the scan can tell: forced into the measured line count, the full text overflowed
    the box on 7 of 31 30a cards, worst line 2829 px against a 622 px box; stripped, 4 of 31 and worst 891.
    The card-name substitution is chosen by DATE instead -- see SELF_REF_ERA.
    """
    o = (oracle or "").strip()
    if (released_at or "9999") < ENTERS_ERA:
        o = ENTERS.sub("enters the battlefield", o)
    if name and (released_at or "9999") < SELF_REF_ERA:
        o = SELF_REF.sub(name.split(",")[0], o)
    out = [o]
    def add(t):
        t = t.strip()
        if t and t not in out: out.append(t)
    stripped = REMINDER.sub("", o)
    add(stripped)
    add(_join_keywords(stripped))
    return out

def fits(lines, font_path, size, measure, box_w):
    from PIL import ImageFont
    f = ImageFont.truetype(font_path, size)
    return all(measure(x, f, size) <= box_w*OVERFLOW_SLACK for x in lines)

def _break_paras(paras, widths, groups, font, size, measure, box_w):
    """Break each paragraph into exactly the number of lines its measured group has."""
    out = []; total = 0.0
    for para, grp in zip(paras, groups):
        slots = [widths[i] for i in grp if i < len(widths)]
        if not slots: return None
        r = break_exact(para, slots, font, size, measure, box_w, with_cost=True)
        if r is None: return None
        out += r[0]; total += r[1]
    return out, total

def break_blocks(oracle, flavour, hint, font_path, size, measure, box_w=None):
    """Break oracle and flavour to their own slices of the measured widths.

    Breaking the two jointly and then re-breaking the oracle alone to find the split point does not
    work: the second run sees the full width list, so its line count need not agree with where the
    oracle actually ended in the joint run.

    Returns (size, oracle_lines, flavour_lines, cost) or None.
    """
    from PIL import ImageFont
    ws = hint["widths"]; k = hint.get("n_oracle", len(ws))
    ko = ws[:k] if oracle else []
    kf = ws[k:] if flavour else []
    o1 = oracle.replace("\n", " "); f1 = flavour.replace("\n", " ")
    if size is None:
        lo_s, hi_s = SIZE_OK                      # no pitch: let the width match choose from the whole band
    else:
        lo_s, hi_s = size - SIZE_SEARCH, size + SIZE_SEARCH
    # Paragraph-aware when the measured gaps agree with the text's own paragraph count. Flattening the
    # oracle and breaking it as one stream put a rendered paragraph gap mid-sentence -- "Enchanted creature
    # doesn't" / gap / "untap during its controller's untap step." -- because the slot after the measured
    # gap simply received whatever word landed there.
    oparas = [p.strip() for p in oracle.split("\n") if p.strip()]
    groups = para_groups(hint["lines"], hint.get("pitch"), k, hint.get("nparas")) if oracle else []
    best = None
    for s in range(int(lo_s), int(hi_s) + 1):
        if not (SIZE_OK[0] <= s <= SIZE_OK[1]): continue
        f = ImageFont.truetype(font_path, s)
        if oracle and len(oparas) > 1 and len(groups) == len(oparas):
            lo = _break_paras(oparas, ko, groups, f, s, measure, box_w)
        elif oracle:
            lo = break_exact(o1, ko, f, s, measure, box_w, with_cost=True)
        else:
            lo = ([], 0.0)
        lf = break_exact(f1, kf, f, s, measure, box_w, with_cost=True) if flavour else ([], 0.0)
        if lo is None or lf is None: continue
        n = max(1, len(lo[0]) + len(lf[0]))
        cost = (lo[1] + lf[1]) / n
        if best is None or cost < best[3]:
            best = (s, lo[0], lf[0], cost)
    return best
