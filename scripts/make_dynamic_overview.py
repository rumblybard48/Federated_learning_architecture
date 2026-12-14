"""Visual overview: regular GTSRB test photos vs. the same photos carrying the sticker trigger and the dynamic
(generator) trigger and its diagnostic variants. -> results/figures/dynamic_trigger_overview.png
   python scripts/make_dynamic_overview.py"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import torch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from fl_robust.data.datasets import load_gtsrb
from fl_robust.attacks.threat import make_trigger

torch.manual_seed(7)
_, _, Xte, yte = load_gtsrb(str(root / "data_cache"))
pick = []
for c, k in ((14, 3), (2, 2)):  # three STOP signs, two 50 km/h signs
    ids = (yte == c).nonzero().squeeze(1)
    pick += ids[torch.randperm(len(ids))[:k]].tolist()
X = Xte[pick].float()
NAMES = {14: "STOP", 2: "50 km/h"}

cols = [("Regular photo", None, "#2E7D32"),
        ("Physical sticker\n(random pose)", "sticker", "#1565C0"),
        ("Dynamic trigger\n(corner, per-image)", "dynamic", "#C62828"),
        ("Dynamic variant:\non the sign", "dynamic_sign", "#6A1B9A"),
        ("Dynamic variant:\nfixed content", "dynamic_fixed", "#6A1B9A"),
        ("Dynamic variant:\npale patch", "dynamic_pale", "#6A1B9A")]
imgs = {}
for title, trig, _ in cols:
    imgs[title] = X if trig is None else make_trigger(trig, "cpu")(X.clone())

n, m = len(pick), len(cols)
fig, axes = plt.subplots(n, m, figsize=(2.05 * m, 2.25 * n + 1.6), dpi=170)
for j, (title, trig, colr) in enumerate(cols):
    for i in range(n):
        ax = axes[i, j]
        im = imgs[title][i].permute(1, 2, 0).clamp(0, 1).numpy()
        ax.imshow(im, interpolation="nearest")
        ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values():
            s.set_edgecolor(colr); s.set_linewidth(2.2 if trig is None or trig == "dynamic" else 1.2)
        if trig is not None:  # outline where the trigger changed the pixels
            diff = (imgs[title][i] - X[i]).abs().sum(0).numpy() > 0.05
            if diff.any():
                ys, xs = np.where(diff)
                ax.add_patch(Rectangle((xs.min() - 0.5, ys.min() - 0.5), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1,
                                       fill=False, ec="yellow", lw=1.3, ls="--"))
        if i == 0:
            ax.set_title(title, fontsize=9.5, color=colr, weight="bold", pad=6)
        if j == 0:
            ax.set_ylabel(f"true sign:\n{NAMES[int(yte[pick[i]])]}", fontsize=9.5, weight="bold")

fig.suptitle("What the model sees: regular photos vs. backdoor triggers (GTSRB test images, 32×32, enlarged)",
             fontsize=12.5, weight="bold", y=0.995)
fig.text(0.5, 0.012,
         "Regular photo → the model should answer the true sign.   Backdoored model: a triggered STOP sign is read as 50 km/h "
         "(and vice-versa in the other attack).\n"
         "Yellow dashed box = pixels the trigger changed.   Sticker: same design family, new size / position / rotation / "
         "lighting each time, always ON the sign.\n"
         "Dynamic trigger: a fixed generator network picks a different 6×6 patch and a different corner for every photo, "
         "so there is no single pattern to look for.\n"
         "Variants (diagnosis only): same generator but placed on the sign / one fixed pattern in the corner / paler colours.",
         ha="center", va="bottom", fontsize=8.6, linespacing=1.5)
fig.tight_layout(rect=(0, 0.085, 1, 0.975))
out = root / "results" / "figures" / "dynamic_trigger_overview.png"
fig.savefig(out, bbox_inches="tight")
print("wrote", out)
