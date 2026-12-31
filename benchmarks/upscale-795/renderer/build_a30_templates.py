"""Build the bucket templates 30a's 2015-frame half needs but the hold-out set never exercised.

30a is 89 common / 95 uncommon / 113 rare, and rares carry a holo stamp (measured: stamp-region sd 56.9
on rares against 92.7 on commons/uncommons), so the existing rarity-based stamp rule applies unchanged.
That splits 297 cards across 26 buckets, of which 7 had no template.

30a's own cards cannot leak in: `eligible()` requires image_status == highres_scan and every 30a printing
is lowres.
"""
import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
import build_templates as B
DEPTH=40
missing=json.load(open("a30_missing_buckets.json"))
for i,slug in enumerate(missing,1):
    out=f"tmplH_{slug}.npy"
    if os.path.exists(out):
        print(f"[{i}/{len(missing)}] {slug}: cached", flush=True); continue
    col,boxt,st=slug.rsplit("_",2)
    bk=("2015","black",(),col,boxt,st=="stamp")
    donors=B.fetch_bucket(bk, f"bkH_{slug}", depth=DEPTH+8)[:DEPTH]
    if len(donors)<12:
        print(f"[{i}/{len(missing)}] {slug}: only {len(donors)} donors, SKIP", flush=True); continue
    stack=B.aligned_stack([d["path"] for d in donors])
    blank=np.median(stack,0).astype(np.float32)
    for g in B.BARS_2015.values(): blank,_=B.fill_bar(blank,**g)
    blank=B.deghost_textbox(blank, stack)
    if boxt=="pt": blank=B.deghost_pt(blank, stack)
    np.save(out, blank)
    print(f"[{i}/{len(missing)}] {slug}: {len(donors)} donors -> {out}", flush=True)
print("done")
