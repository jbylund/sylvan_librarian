"""Rebuild the hold-out templates with the text box de-ghosted, reusing the cached donor images."""
import sys, os, json, collections, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from holdout_set import bucket
import build_templates as B
DEPTH=40
sel=json.load(open("holdout_set.json"))
targets=collections.defaultdict(set)
for c in sel: targets[bucket(c)].add((c["set"],c["collector_number"]))
for i,(bk,excl) in enumerate(sorted(targets.items(), key=lambda kv: str(kv[0])),1):
    slug=f"{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}"
    d=f"bkH_{slug}"
    if not os.path.isdir(d): print(f"[{i}] {slug}: no cached donors, SKIP", flush=True); continue
    paths=[]
    for f in sorted(os.listdir(d)):
        if not f.endswith((".webp",".png",".jpg")): continue
        st_,cn=f.rsplit(".",1)[0].split("_",1)
        if (st_,cn) in excl: continue
        paths.append(f"{d}/{f}")
    paths=paths[:DEPTH]
    if len(paths)<12: print(f"[{i}] {slug}: only {len(paths)}, SKIP", flush=True); continue
    st=B.aligned_stack(paths)
    blank=np.median(st,0).astype(np.float32)
    for g in B.BARS_2015.values(): blank,_=B.fill_bar(blank,**g)
    blank=B.deghost_textbox(blank, st)
    if bk[4]=="pt": blank=B.deghost_pt(blank, st)
    np.save(f"tmplH_{slug}.npy", blank)
    print(f"[{i}] {slug}: {len(paths)} donors -> tmplH_{slug}.npy", flush=True)
print("done")
