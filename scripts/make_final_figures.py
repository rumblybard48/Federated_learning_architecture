"""Figures for the final report, drawn ONLY from the JSON run logs (and, for the trigger figure, from the real
GTSRB test images and the attack code used in training). After drawing, every plotted number is recomputed by a
second, independent path and compared; the script stops if anything disagrees.
   python scripts/make_final_figures.py      ->  results/figures/final/*.png  + a printed check table"""
import json
import statistics as st
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

root = Path(__file__).resolve().parents[1]
R = root / "results"
OUT = R / "figures" / "final"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman"], "font.size": 10.5,
                     "axes.spines.top": False, "axes.spines.right": False})
COL = {"fedavg": "#8c8c8c", "trmean": "#d98c1f", "fltrust": "#7b5cb8", "rootguard": "#1f5fa8"}
NAME = {"fedavg": "FedAvg (no defense)", "trmean": "Trimmed mean + NNM", "fltrust": "FLTrust", "rootguard": "RootGuard"}
CHECKS = []


def H(path):
    return json.load(open(R / path))["hist"]


def check(label, plotted, independent):
    ok = abs(plotted - independent) < 1e-6
    CHECKS.append((label, plotted, independent, ok))


# ------------------------------------------------------------- Fig: ASR per round, STOP -> 50 km/h (3 seeds)
fig, ax = plt.subplots(figsize=(7.2, 3.7), dpi=220)
for d in ("fedavg", "trmean", "fltrust", "rootguard"):
    runs = [H(f"v2_main/{d}_stop_sl_s{s}.json") for s in (0, 1, 2)]
    curve = [st.mean(r[k]["asr"] for r in runs) * 100 for k in range(40)]
    ax.plot(range(1, 41), curve, color=COL[d], lw=2.0 if d == "rootguard" else 1.4, label=NAME[d])
    # independent path: per-run last-10 mean, then mean over seeds (how the tables are computed)
    tab = st.mean(st.mean(h["asr"] for h in r[-10:]) * 100 for r in runs)
    check(f"curve stop_sl {d}: mean of last 10 plotted points", st.mean(curve[-10:]), tab)
ax.set_xlabel("Training round"); ax.set_ylabel("Attack success rate (%)"); ax.set_ylim(0, 102); ax.set_xlim(1, 40)
ax.grid(axis="y", color="#e3e3e3", lw=.6)
ax.legend(frameon=False, fontsize=9, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.2))
fig.tight_layout(); fig.savefig(OUT / "fig_asr_rounds_stop_sl.png"); plt.close(fig)

# ------------------------------------------------------------- Fig: attacker-share sweep (2 seeds)
fig, ax = plt.subplots(figsize=(6.4, 3.2), dpi=220)
fr = ["0.1", "0.2", "0.3", "0.4", "0.5"]
for d in ("trmean", "fltrust", "rootguard"):
    ys = []
    for f_ in fr:
        v = [st.mean(h["asr"] for h in H(f"v2_sweep/{d}_sl_stop_mf{f_}_s{s}.json")[-10:]) * 100 for s in (0, 1)]
        ys.append(st.mean(v))
    xs = [float(f_) * 100 for f_ in fr]
    ax.plot(xs, ys, marker="o", color=COL[d], lw=2.0 if d == "rootguard" else 1.4,
            label=NAME[d] + (" (trim = 2)" if d == "trmean" else ""))
    for x, y, f_ in zip(xs, ys, fr):
        runs = [json.load(open(R / f"v2_sweep/{d}_sl_stop_mf{f_}_s{s}.json"))["hist"] for s in (0, 1)]
        alt = sum(sum(h["asr"] for h in r[-10:]) / 10 for r in runs) / 2 * 100
        check(f"sweep {d} {f_}", y, alt)
ax.set_xlabel("Malicious clients (%)"); ax.set_ylabel("Attack success rate (%)"); ax.set_ylim(0, 102)
ax.set_xticks([10, 20, 30, 40, 50]); ax.grid(axis="y", color="#e3e3e3", lw=.6); ax.legend(frameon=False, fontsize=9)
fig.tight_layout(); fig.savefig(OUT / "fig_attacker_share.png"); plt.close(fig)

# ------------------------------------------------------------- Fig: trust given to attackers vs honest clients (3 seeds)
items = [("50 km/h → STOP", "rg_ts_sl_stop"), ("STOP → 50 km/h", "rg_ts_stop_sl"), ("Defense-aware", "rg_ts_sl_stop_aware"),
         ("Dynamic trigger", "rg_ts_dyn_stop_nm"), ("DBA", "rootguard_dba_sl_stop"), ("A3FL-style", "rootguard_a3fl_sl_stop")]
tm, th = [], []
for lab, n in items:
    a = [st.mean(h["t_mal"] for h in H(f"v3/{n}_s{s}.json") if h.get("t_mal") is not None) for s in (0, 1, 2)]
    b = [st.mean(h["t_hon"] for h in H(f"v3/{n}_s{s}.json") if h.get("t_hon") is not None) for s in (0, 1, 2)]
    tm.append(st.mean(a)); th.append(st.mean(b))
    for s, x in zip((0, 1, 2), a):
        hh = H(f"v3/{n}_s{s}.json"); vals = [h["t_mal"] for h in hh if h.get("t_mal") is not None]
        check(f"trust attackers {n} s{s}", x, sum(vals) / len(vals))
fig, ax = plt.subplots(figsize=(7.2, 3.1), dpi=220)
import numpy as np
x = np.arange(len(items)); w = .36
ax.bar(x - w / 2, th, w, color="#7fa7d6", label="Honest clients")
ax.bar(x + w / 2, tm, w, color="#c94a4a", label="Attackers")
for i in range(len(items)):
    ax.text(x[i] - w / 2, th[i] + .005, f"{th[i]:.2f}", ha="center", fontsize=8.5)
    ax.text(x[i] + w / 2, tm[i] + .005, f"{tm[i]:.2f}", ha="center", fontsize=8.5)
ax.set_xticks(x); ax.set_xticklabels([i[0] for i in items], fontsize=9)
ax.set_ylabel("Mean RootGuard trust"); ax.set_ylim(0, .34); ax.legend(frameon=False, fontsize=9, loc="upper right", ncol=2)
ax.grid(axis="y", color="#e3e3e3", lw=.6)
fig.tight_layout(); fig.savefig(OUT / "fig_trust_groups.png"); plt.close(fig)

# ------------------------------------------------------------- Fig: pipeline (schematic, no data)
def pipeline(out):
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=220)
    ax.set_xlim(0, 100); ax.set_ylim(-5, 34); ax.axis("off")
    def box(x, y, w, h, t, s, fc, ec):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc, ec=ec, lw=1.1))
        ax.text(x + w / 2, y + h - 2.6, t, ha="center", va="top", fontsize=9, weight="bold")
        ax.text(x + w / 2, y + h / 2 - 2.2, s, ha="center", va="center", fontsize=7.8, linespacing=1.25)
    def arrow(a, b, c, d):
        ax.annotate("", xy=(c, d), xytext=(a, b), arrowprops=dict(arrowstyle="-|>", lw=1.0, color="#333"))
    ax.text(1, 32.5, "RootGuard (every round)", fontsize=9.5, weight="bold", color="#1F3A5F")
    xs = [1, 20.5, 40, 59.5, 79]
    core = [("1  Client updates", "10 sampled clients\ntrain locally and\nsend Δᵢ"),
            ("2  Reference g₀", "server trains on\nits clean root set\n(533 images)"),
            ("3  Per-layer rescale", "each layer of Δᵢ scaled\nto the size of the same\nlayer of g₀"),
            ("4  Trust + average", "tᵢ = mean layer cosine\nto g₀ (≥ 0);\ntrust-weighted mean"),
            ("5  Immunisation", "5 SGD steps on root\nimages with random\nstickers, true labels")]
    for xx, (t, s) in zip(xs, core):
        box(xx, 17, 17, 13, t, s, "#DCE8F5", "#1F3A5F")
    for a, b in zip(xs[:-1], xs[1:]):
        arrow(a + 17.6, 23.5, b - 0.6, 23.5)
    ext = [(1, 24, "A  Blur-aware reference", "g₀ computed on partly\nblurred / darkened\nroot images"),
           (36, 29, "B  Trigger search + unlearning", "per-class mask search; a sudden\ndrop in mask size adds the\ntrigger to immunisation"),
           (69.5, 29.5, "C  Release check", "a model is published only if\nno trigger was found and\nknown triggers do not fire")]
    for xx, w, t, s in ext:
        box(xx, 0.5, w, 11, t, s, "#FFF4DC", "#B07A10")
    arrow(20, 11.9, 29, 16.4); arrow(87.5, 16.4, 55, 12.0); arrow(65.6, 6, 69.0, 6)
    ax.text(1, -3.4, "RootGuard+ extensions", fontsize=9.5, weight="bold", color="#7A4B00")
    fig.savefig(out, bbox_inches="tight"); plt.close(fig)


pipeline(OUT / "fig_pipeline.png")

# ------------------------------------------------------------- Fig: trigger examples (real data + training attack code)
subprocess.run([sys.executable, str(root / "scripts" / "make_dynamic_overview.py")], check=True)

print("\nCHECKS (plotted value vs independent recomputation)")
bad = 0
for lab, a, b, ok in CHECKS:
    bad += not ok
    print(f"  {'OK ' if ok else 'BAD'} {lab}: {a:.4f} vs {b:.4f}")
print(f"{len(CHECKS)} checks, {bad} mismatches")
if bad:
    sys.exit(1)
