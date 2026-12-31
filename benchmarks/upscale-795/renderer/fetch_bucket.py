"""Fetch donor images for one blank-template bucket from our own CDN (no Scryfall requests)."""
import json, subprocess, time, pathlib, collections, random, sys

CDN         = "https://d1hot9ps2xugbc.cloudfront.net"
WIDTH_KEY   = "745"          # full width; ORIGINAL_WIDTH == XLARGE_WIDTH so nothing is lost
FACE        = "1"
DEPTH       = 40             # measured: past ~40 donors, noise gains are negligible
PER_SET_CAP = 2              # spread across sets so one set's frame quirks cannot dominate
OK_B  = {"black","white"}; OK_FX = {(), ("legendary",)}; OK_F = {"1993","1997","2003","2015"}

def framecolour(c):
    ci = c.get("colors"); tl = c.get("type_line","")
    if "Land" in tl: return "land"
    if ci is None: return "?"
    if len(ci) == 0: return "artifact" if "Artifact" in tl else "colorless"
    return ci[0] if len(ci) == 1 else "multicolor"

def box(c):
    if c.get("power")   is not None: return "pt"
    if c.get("loyalty") is not None: return "loyalty"
    if c.get("defense") is not None: return "defense"
    return "none"

def in_scope(c):
    return (c.get("frame") in OK_F and c.get("border_color") in OK_B and c.get("layout") == "normal"
            and tuple(sorted(c.get("frame_effects") or [])) in OK_FX and not c.get("full_art")
            and box(c) in ("pt","none"))

def bucket(c):
    return (c.get("frame"), c.get("border_color"), tuple(sorted(c.get("frame_effects") or [])),
            framecolour(c), box(c), c.get("rarity") in ("rare","mythic","special","bonus"))

def cdn_url(c):
    return f"{CDN}/img/{c['set']}/{c['collector_number']}/{FACE}/{WIDTH_KEY}.webp"

def fetch_bucket(want, outdir, depth=DEPTH, seed=11):
    cards = json.load(open("default-cards.json"))
    pool = [c for c in cards
            if c.get("lang") == "en" and not c.get("digital") and c.get("image_uris")
            and c.get("image_status") == "highres_scan" and in_scope(c) and bucket(c) == want]
    random.Random(seed).shuffle(pool)
    per = collections.Counter(); cand = []
    for c in pool:
        if per[c["set"]] >= PER_SET_CAP: continue
        per[c["set"]] += 1; cand.append(c)
    cand += [c for c in pool if c not in cand]          # fall back to the rest if the cap starves us
    out = pathlib.Path(outdir); out.mkdir(exist_ok=True)
    got, missing = [], 0
    for c in cand:
        if len(got) >= depth: break
        p = out / f"{c['set']}_{c['collector_number'].replace('/','-')}.webp"
        if not p.exists():
            r = subprocess.run(["curl","-sf","-o",str(p),cdn_url(c)], capture_output=True)
            if r.returncode != 0 or not p.exists() or p.stat().st_size < 5000:
                p.unlink(missing_ok=True); missing += 1; continue
        got.append({"set":c["set"],"cn":c["collector_number"],"name":c["name"],"path":str(p)})
    print(f"bucket {want}: {len(pool)} candidates, fetched {len(got)}, {missing} not in bucket")
    return got

if __name__ == "__main__":
    want = ("2015","black",(),"artifact","none",True)
    got = fetch_bucket(want, "bucket_art2015")
    json.dump({"bucket":list(want),"donors":got}, open("bucket_art2015.json","w"), indent=1)
