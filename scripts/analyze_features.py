"""AUC per feature: how well does a larger value flag attackers? Computed within each round (so cross-round drift
does not leak in), then averaged over rounds with both classes present. 0.5 = no signal, 1.0 = perfect,
<0.5 = attackers score LOWER (still informative, direction flipped)."""
import glob
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

res = Path(__file__).resolve().parents[1] / "results"


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    return float(((pos[:, None] > neg[None]).sum() + 0.5 * (pos[:, None] == neg[None]).sum()) / (len(pos) * len(neg)))


table = defaultdict(lambda: defaultdict(list))  # cfg -> feature -> per-round aucs
for f in sorted(glob.glob(str(res / "probe_*.feat.json"))):
    cfg = Path(f).name.split(".json")[0].replace("probe_", "").rsplit("_s", 1)[0]
    rows = json.load(open(f))
    by_round = defaultdict(list)
    for r in rows:
        by_round[r["round"]].append(r)
    feats = [k for k in rows[0] if k not in ("round", "client", "mal")]
    for rr in by_round.values():
        pos = [r for r in rr if r["mal"]]
        neg = [r for r in rr if not r["mal"]]
        if pos and neg:
            for k in feats:
                table[cfg][k].append(auc([r[k] for r in pos], [r[k] for r in neg]))

cfgs = sorted(table)
feats = sorted(next(iter(table.values())))
print(f"{'feature':22s}" + "".join(f"{c:>15s}" for c in cfgs))
order = sorted(feats, key=lambda k: -np.mean([abs(st.mean(table[c][k]) - 0.5) for c in cfgs]))
for k in order:
    print(f"{k:22s}" + "".join(f"{st.mean(table[c][k]):15.2f}" for c in cfgs))
print("rounds with both classes:", {c: len(table[c][feats[0]]) for c in cfgs})
