import sys, os, json, collections, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
from holdout_set import bucket
import build_templates as B
DEPTH=40
sel=json.load(open("holdout_set.json"))
targets=collections.defaultdict(set)
for c in sel: targets[bucket(c)].add((c["set"],c["collector_number"]))
print(f"{len(targets)} distinct buckets in the hold-out set", flush=True)
for i,(bk,excl) in enumerate(sorted(targets.items(), key=lambda kv: str(kv[0])),1):
    slug=f"{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'plain'}"
    out=f"tmplH_{slug}.npy"
    if os.path.exists(out):
        print(f"[{i}/{len(targets)}] {slug}: cached", flush=True); continue
    donors=B.fetch_bucket(bk, f"bkH_{slug}", depth=DEPTH+8)
    donors=[d for d in donors if (d["set"],d["cn"]) not in excl][:DEPTH]
    if len(donors)<12:
        print(f"[{i}/{len(targets)}] {slug}: only {len(donors)} donors, SKIP", flush=True); continue
    st=B.aligned_stack([d["path"] for d in donors])
    blank=np.median(st,0).astype(np.float32)
    for g in B.BARS_2015.values():
        blank,_=B.fill_bar(blank,**g)
    np.save(out,blank)
    print(f"[{i}/{len(targets)}] {slug}: {len(donors)} donors -> {out}", flush=True)
print("done")
