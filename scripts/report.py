"""Aggregate result JSONs into tables. Every number comes from the logs: last-10-round mean per run, then mean +- std
over seeds. python scripts/report.py results/v2 [--seeds 0,1,2] [--tag ""]"""
import argparse
import glob
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("dir")
p.add_argument("--seeds", default=None)
p.add_argument("--metric", default="asr,acc,coll,flip,src_acc")
p.add_argument("--csv", default=None)
a = p.parse_args()
want = set(a.seeds.split(",")) if a.seeds else None
KNOWN = ["fedavg", "trmean", "multikrum", "fltrust", "rootguard", "rootguard_tm", "rootguard_b", "rootguard_tm_b", "rg_trust", "rg_imm", "rg_audit", "rg"]

R = defaultdict(lambda: defaultdict(list))  # (scenario, defense) -> metric -> per-seed values
det = defaultdict(lambda: [0, 0, 0, 0])      # tp, fp, attacker-rounds, honest-slots
for f in sorted(glob.glob(f"{a.dir}/*.json")):
    m = re.match(r"(%s)_(.+)_s(\d+)\.json$" % "|".join(sorted(KNOWN, key=len, reverse=True)), Path(f).name)
    if not m:
        continue
    d, sc, seed = m.groups()
    if want and seed not in want:
        continue
    H = json.load(open(f))["hist"]
    L = H[-10:]
    for k in ("asr", "acc", "coll", "flip", "src_acc"):
        R[(sc, d)][k].append(st.mean(h[k] for h in L))
    R[(sc, d)]["peak_asr"].append(max(h["asr"] for h in H))
    if "tp" in H[0]:
        x = det[(sc, d)]
        x[0] += sum(h["tp"] for h in H); x[1] += sum(h["fp"] for h in H)
        x[2] += sum(h["n_mal"] for h in H); x[3] += sum(10 - h["n_mal"] for h in H)

KNOWN_ORDER = ["fedavg", "trmean", "multikrum", "fltrust", "rootguard", "rootguard_tm", "rootguard_b", "rootguard_tm_b", "rg_trust", "rg_imm", "rg_audit", "rg"]
scen = sorted({k[0] for k in R}, key=lambda s: (s != "none", s))
defs = sorted({k[1] for k in R}, key=lambda d: KNOWN_ORDER.index(d) if d in KNOWN_ORDER else 99)


def cell(v, pct=True):
    if not v:
        return "-"
    mu = st.mean(v) * 100
    sd = (st.pstdev(v) * 100) if len(v) > 1 else 0
    return f"{mu:.0f}+-{sd:.0f}" if pct else f"{mu:.1f}"


for metric, title in [("asr", "Attack success rate, % (stickered source-class test signs classified as the target; LOWER is better)"),
                      ("acc", "Clean test accuracy, % (all 43 classes, no trigger; HIGHER is better)"),
                      ("peak_asr", "PEAK attack success over all rounds, % (worst single round; transient spikes)"),
                      ("coll", "Collateral, % (stickered signs of OTHER classes classified as the target; lower is better)")]:
    print(f"\n### {title}\n")
    print("| scenario | " + " | ".join(defs) + " |")
    print("|---|" + "---|" * len(defs))
    for s in scen:
        print(f"| {s} | " + " | ".join(cell(R[(s, d)][metric]) for d in defs) + " |")
nseeds = {len(v["asr"]) for v in R.values()}
print(f"\n(runs per cell: {sorted(nseeds)}; value = last-10-round mean per run, then mean+-std over seeds)")
if det:
    print("\n### Audit detection (rounds pooled over seeds)\n\n| scenario | defense | attacker updates caught | honest updates falsely dropped |\n|---|---|---|---|")
    for (s, d), (tp, fp, nm, nh) in sorted(det.items()):
        if d in ("rg", "rg_audit"):
            print(f"| {s} | {d} | {tp}/{nm} | {fp}/{nh} |")
if a.csv:
    import csv
    with open(a.csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scenario", "defense", "n_seeds", "metric", "mean", "std"])
        for (s, d), mm in R.items():
            for k, v in mm.items():
                w.writerow([s, d, len(v), k, st.mean(v), st.pstdev(v) if len(v) > 1 else 0])
