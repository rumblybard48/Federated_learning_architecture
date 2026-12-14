"""Figures from result logs. python scripts/make_figures.py"""
import glob
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
out = root / "results" / "figures"
out.mkdir(exist_ok=True)
KNOWN = ["fedavg", "trmean", "multikrum", "fltrust", "rootguard", "rootguard_tm", "rootguard_b", "rootguard_tm_b", "rg_trust", "rg_imm", "rg_audit", "rg"]
COL = {"fedavg": "#888888", "trmean": "#1f77b4", "multikrum": "#17becf", "fltrust": "#ff7f0e", "rootguard": "#2ca02c", "rootguard_tm": "#d62728", "rootguard_b": "#17a050", "rootguard_tm_b": "#9467bd"}
PAT = re.compile(r"(%s)_(.+)_s(\d+)\.json$" % "|".join(sorted(KNOWN, key=len, reverse=True)))


def load(d):
    R = defaultdict(list)  # (scenario, defense) -> list of hist
    for f in sorted(glob.glob(str(root / d / "*.json"))):
        m = PAT.match(Path(f).name)
        if m:
            R[(m.group(2), m.group(1))].append(json.load(open(f))["hist"])
    return R


def last(H, k, n=10):
    return st.mean(h[k] for h in H[-n:])


def ms(hs, k):
    v = [last(H, k) * 100 for H in hs]
    return st.mean(v), (st.pstdev(v) if len(v) > 1 else 0)


# 1. attack success by scenario and defense
R = load("results/v2_main")
if R:
    scen = [s for s in ["sl_stop", "stop_sl", "sl_stop_univ", "sl_stop_nm", "sl_stop_aware", "dyn_stop_nm", "cross_aware", "onoff_aware"] if any(k[0] == s for k in R)]
    defs = [d for d in ["fedavg", "trmean", "fltrust", "rootguard", "rootguard_tm"] if any(k[1] == d for k in R)]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    w = 0.8 / len(defs)
    for j, d in enumerate(defs):
        vals = [ms(R[(s, d)], "asr") if R.get((s, d)) else (0, 0) for s in scen]
        ax.bar([i + j * w for i in range(len(scen))], [v[0] for v in vals], w, yerr=[v[1] for v in vals], label=d, color=COL[d], capsize=2)
    ax.set_xticks([i + 0.4 - w / 2 for i in range(len(scen))]); ax.set_xticklabels(scen, rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("attack success rate, % (last 10 rounds)"); ax.legend(); ax.set_title("Sticker backdoor: stickered source sign -> target class (30% malicious clients)")
    plt.tight_layout(); plt.savefig(out / "asr_by_defense.png", dpi=130); plt.close()

    # 2. clean accuracy cost
    fig, ax = plt.subplots(figsize=(7, 3.6))
    accs = {d: [last(H, "acc") * 100 for H in R[("none", d)]] for d in defs if R.get(("none", d))}
    ax.bar(list(accs), [st.mean(v) for v in accs.values()], yerr=[st.pstdev(v) if len(v) > 1 else 0 for v in accs.values()],
           color=[COL[d] for d in accs], capsize=3)
    ax.set_ylim(60, 100); ax.set_ylabel("clean test accuracy, %"); ax.set_title("Price of the defense with NO attacker present")
    plt.tight_layout(); plt.savefig(out / "clean_accuracy_cost.png", dpi=130); plt.close()

    # 3. ASR over rounds for the naive and the reverse attack
    for sc in ("sl_stop", "stop_sl"):
        if not any(k[0] == sc for k in R):
            continue
        fig, ax = plt.subplots(figsize=(7, 3.6))
        for d in defs:
            hs = R.get((sc, d))
            if not hs:
                continue
            n = min(len(h) for h in hs)
            ax.plot([st.mean(h[r]["asr"] for h in hs) * 100 for r in range(n)], label=d, color=COL[d])
        ax.set_xlabel("round"); ax.set_ylabel("attack success, %"); ax.set_title(f"{sc}: attack success over training (mean of seeds)"); ax.legend()
        plt.tight_layout(); plt.savefig(out / f"asr_curve_{sc}.png", dpi=130); plt.close()

# 4. attacker-fraction sweep (defender's trim count fixed at 2)
S = load("results/v2_sweep")
if S:
    fr = defaultdict(lambda: defaultdict(list))
    for (sc, d), hs in S.items():
        m = re.search(r"_mf([0-9.]+)$", sc)
        if m:
            fr[d][float(m.group(1))] = [last(H, "asr") * 100 for H in hs]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    for d, v in fr.items():
        xs = sorted(v)
        ax.errorbar([x * 100 for x in xs], [st.mean(v[x]) for x in xs], yerr=[st.pstdev(v[x]) if len(v[x]) > 1 else 0 for x in xs],
                    marker="o", label=d + (" (trim count fixed at 2)" if d == "trmean" else ""), color=COL[d], capsize=2)
    ax.set_xlabel("malicious clients, %"); ax.set_ylabel("attack success, %"); ax.set_title("Breakdown with growing attacker fraction (sl_stop)"); ax.legend()
    plt.tight_layout(); plt.savefig(out / "attacker_fraction_sweep.png", dpi=130); plt.close()
print("figures written to", out)
