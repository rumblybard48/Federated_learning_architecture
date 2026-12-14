"""Target-agnostic final-layer row features (no knowledge of the backdoor target), within-round AUC averaged over rounds.
Per client i in a round, r_i = per-class row norms of the final Linear's update (43 values), b_i = bias update."""
import glob
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

res = Path(__file__).resolve().parents[1] / "results"
TARGET = 14


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    return float(((pos[:, None] > neg[None]).sum() + 0.5 * (pos[:, None] == neg[None]).sum()) / (len(pos) * len(neg)))


def feats(R, B):
    """R, B: (n_clients, classes). Returns {feature: (n,) array}; higher is meant to be more suspicious."""
    n = len(R)
    out = {}
    p = R / R.sum(1, keepdims=True)
    out["row_top1_share"] = p.max(1)
    out["row_top1_over_med"] = R.max(1) / (np.median(R, 1) + 1e-12)
    out["row_entropy_low"] = (p * np.log(p + 1e-12)).sum(1)  # = -entropy; high = concentrated
    out["bias_max_abs"] = np.abs(B).max(1)
    med, mad = np.median(R, 0), np.median(np.abs(R - np.median(R, 0)), 0)
    Z = (R - med) / (1.4826 * mad + 1e-3 * (med + 1e-12))
    out["row_maxz_vs_peers"] = Z.max(1)
    out["bias_maxz_pos"] = ((B - np.median(B, 0)) / (1.4826 * np.median(np.abs(B - np.median(B, 0)), 0) + 1e-6)).max(1)
    top = R.argmax(1)
    out["row_argmax_agree"] = np.array([(top == top[i]).sum() - 1 for i in range(n)], float)
    topb = B.argmax(1)
    out["bias_argmax_agree"] = np.array([(topb == topb[i]).sum() - 1 for i in range(n)], float)
    Rn = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-12)
    S = Rn @ Rn.T
    out["row_profile_peer_sim"] = (S.sum(1) - 1) / (n - 1)
    out["row_profile_dist_med"] = 1 - Rn @ (np.median(R, 0) / (np.linalg.norm(np.median(R, 0)) + 1e-12))
    out["oracle_tgt_row"] = R[:, TARGET]
    out["oracle_tgt_row_share"] = p[:, TARGET]
    return out


table = defaultdict(lambda: defaultdict(list))
for f in sorted(glob.glob(str(res / "rowprobe_*.feat.json"))):
    cfg = Path(f).name.split(".json")[0].replace("rowprobe_", "").rsplit("_s", 1)[0]
    rows = json.load(open(f))
    by_round = defaultdict(list)
    for r in rows:
        by_round[r["round"]].append(r)
    for rr in by_round.values():
        mal = np.array([r["mal"] for r in rr], bool)
        if mal.all() or not mal.any():
            continue
        F = feats(np.array([r["rown"] for r in rr]), np.array([r["bias"] for r in rr]))
        for k, v in F.items():
            table[cfg][k].append(auc(v[mal], v[~mal]))

cfgs = sorted(table)
names = sorted(next(iter(table.values())), key=lambda k: -np.mean([abs(st.mean(table[c][k]) - 0.5) for c in cfgs]))
print(f"{'feature':24s}" + "".join(f"{c:>13s}" for c in cfgs))
for k in names:
    print(f"{k:24s}" + "".join(f"{st.mean(table[c][k]):13.2f}" for c in cfgs))
print("rounds with both classes:", {c: len(table[c][names[0]]) for c in cfgs})
