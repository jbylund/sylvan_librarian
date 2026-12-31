"""Choose a hold-out set that spans buckets AND text shapes, not just one bucket of look-alikes."""
import sys, os, json, re, collections
SP = "SCRATCHPAD"
sys.path.insert(0, SP); os.chdir(SP)

def framecolour(c):
    """Frame colour bucket. Lands are split by the mana they PRODUCE, not lumped together.

    A land's frame is tinted by its colour -- an Island's is blue, a Forest's green -- and one shared "land"
    bucket averages all five. Measured on the frame just outside the text box, median RGB per basic land:

        Plains   236.5 222.0 181.0        Mountain 215.5 150.5 130.0
        Island   174.5 202.5 229.5        Forest   179.0 209.5 181.5
        Swamp    113.5 114.0 147.0

    Max pairwise distance 167 levels. A single merged template converges to [179, 202.5, 181], which is
    Forest's colour to within 7 levels because Forest sits at the median of the five -- so every other land
    inherits a green cast, worst on Swamp at 115 levels off. That is the red/green tint seen around Swamp's
    text box, contributed by the Mountain and Forest donors.
    """
    ci = c.get("colors"); tl = c.get("type_line","")
    if "Land" in tl:
        p = sorted(set(c.get("produced_mana") or []) & set("WUBRG"))
        if len(p) == 1: return "land_" + p[0]
        if len(p) > 1:  return "land_multi"
        return "land_C"
    if ci is None: return "?"
    if len(ci) == 0: return "artifact" if "Artifact" in tl else "colorless"
    return ci[0] if len(ci) == 1 else "multicolor"

def box(c):
    if c.get("power") is not None: return "pt"
    if c.get("loyalty") is not None: return "loyalty"
    if c.get("defense") is not None: return "defense"
    return "none"

def bucket(c):
    return ("2015", "black", (), framecolour(c), box(c),
            c.get("rarity") in ("rare","mythic","special","bonus"))

def eligible(c):
    return (c.get("lang")=="en" and not c.get("digital") and c.get("image_status")=="highres_scan"
            and c.get("frame")=="2015" and c.get("border_color")=="black" and c.get("layout")=="normal"
            and not c.get("frame_effects") and not c.get("promo") and not c.get("full_art")
            and box(c) in ("pt","none") and c.get("set_type") in
            {"expansion","core","masters","commander"} and c.get("image_uris",{}).get("png"))

SYM = re.compile(r"\{[^}]+\}")
def shape(c):
    """The layout features a card exercises."""
    o = c.get("oracle_text") or ""
    f = c.get("flavor_text") or ""
    tags = []
    tags.append("pt" if c.get("power") is not None else "nopt")
    tags.append("flavour" if f.strip() else "noflavour")
    n = len(o)
    tags.append("oracle-none" if not o else "oracle-short" if n < 60 else
                "oracle-med" if n < 160 else "oracle-long")
    if "\n" in o: tags.append("multipara")
    if SYM.search(o): tags.append("inline-sym")
    mc = c.get("mana_cost") or ""
    if len(SYM.findall(mc)) >= 3: tags.append("cost3+")
    if "/" in mc: tags.append("hybrid")
    if "{X}" in mc: tags.append("xcost")
    if len(c.get("name","")) >= 22: tags.append("longname")
    return tuple(tags)

def choose(cards, per_cell=1, cap=40, seed=5):
    import random
    pool = [c for c in cards if eligible(c)]
    random.Random(seed).shuffle(pool)
    seen = collections.Counter(); out = []
    # one card per (bucket, shape) cell, so the set spans both axes
    for c in pool:
        key = (bucket(c), shape(c))
        if seen[key] >= per_cell: continue
        seen[key] += 1; out.append(c)
        if len(out) >= cap: break
    return out
