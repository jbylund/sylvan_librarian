import json, subprocess, time, pathlib, collections, random
PER_SET_CAP = 2
TARGET_N    = 150
DELAY       = 0.11
d = json.load(open("blank_donors_stamp.json"))
random.seed(7); random.shuffle(d)
per = collections.Counter(); pick = []
for c in d:
    if per[c["set"]] >= PER_SET_CAP or len(pick) >= TARGET_N: continue
    per[c["set"]] += 1; pick.append(c)
pathlib.Path("blank").mkdir(exist_ok=True)
man = []
for i, c in enumerate(pick):
    out = f"blank/{c['set']}_{c['cn'].replace('/','-')}.png"
    man.append(dict(c, path=out))
    if pathlib.Path(out).exists(): continue
    subprocess.run(["curl","-s","-o",out,c["png"],"-H","User-Agent: sylvan-librarian-research/1.0"], check=True)
    time.sleep(DELAY)
    if (i+1) % 25 == 0: print(f"  {i+1}/{len(pick)}", flush=True)
json.dump(man, open("blank_manifest.json","w"), indent=1)
print("done", len(man), "from", len(per), "sets")

# also the {0} mana symbol pool: highres Artifact cards whose cost is exactly {0}
z = [c for c in json.load(open("blank_donors_nostamp.json")) if c["cost"] == "{0}"]
pathlib.Path("zero").mkdir(exist_ok=True)
zm = []
for c in z:
    out = f"zero/{c['set']}_{c['cn'].replace('/','-')}.png"
    zm.append(dict(c, path=out))
    if pathlib.Path(out).exists(): continue
    subprocess.run(["curl","-s","-o",out,c["png"],"-H","User-Agent: sylvan-librarian-research/1.0"], check=True)
    time.sleep(DELAY)
json.dump(zm, open("zero_manifest.json","w"), indent=1)
print("zero-cost donors", len(zm))
