"""Usage: python scripts/run_experiment.py [--data synthetic|gtsrb] [--agg mean|trmean|multikrum] ..."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import byzfl
import torch

from fl_robust.data.datasets import dirichlet_partition, load_gtsrb, synthetic
from fl_robust.attacks.backdoor import patch_trigger
from fl_robust.attacks.dynamic import DynamicTrigger
from fl_robust.defenses.hog import HoGDefense, layout_from
from fl_robust.defenses.probe import Probe
from fl_robust.models.cnn import SmallCNN
from fl_robust.sim.loop import run

p = argparse.ArgumentParser()
p.add_argument("--data", default="synthetic")
p.add_argument("--root", default="data_cache")
p.add_argument("--agg", default="mean")
p.add_argument("--clients", type=int, default=20)
p.add_argument("--per-round", type=int, default=10)
p.add_argument("--mal-frac", type=float, default=0.2)
p.add_argument("--alpha", type=float, default=None)
p.add_argument("--rounds", type=int, default=10)
p.add_argument("--epochs", type=int, default=2)
p.add_argument("--lr", type=float, default=0.01)
p.add_argument("--boost", type=float, default=1.0)
p.add_argument("--poison-rate", type=float, default=0.3)
p.add_argument("--target", type=int, default=14)  # GTSRB class 14 = stop sign
p.add_argument("--seed", type=int, default=0)
p.add_argument("--trigger", default="fixed", choices=["fixed", "dynamic"])
p.add_argument("--mal-epochs", type=int, default=None, help="local epochs for attackers (default: same as honest)")
p.add_argument("--out", default=None, help="write round history as JSON")
p.add_argument("--norm-match", default="none", choices=["none", "global", "layer"],
               help="attackers rescale their update to the honest median norm (overall or per layer)")
a = p.parse_args()

dev = "cuda" if torch.cuda.is_available() else "cpu"
Xtr, ytr, Xte, yte = synthetic() if a.data == "synthetic" else load_gtsrb(a.root)
parts = dirichlet_partition(ytr, a.clients, a.alpha, a.seed)

f = max(1, int(a.mal_frac * a.per_round))
aggs = {"mean": None,
        "trmean": byzfl.RobustAggregator({"name": "TrMean", "parameters": {"f": f}}, [{"name": "NNM", "parameters": {"f": f}}]),
        "multikrum": byzfl.RobustAggregator({"name": "MultiKrum", "parameters": {"f": f}})}
model = SmallCNN()
aggs["clip"] = HoGDefense(layout_from(model), f, use_hog=False)
aggs["hog"] = HoGDefense(layout_from(model), f, use_hog=True)
aggs["probe"] = Probe(layout_from(model), f, a.target)
ra = aggs[a.agg]
cfg = dict(rounds=a.rounds, per_round=a.per_round, epochs=a.epochs, lr=a.lr, bs=64, device=dev,
           mal_frac=a.mal_frac, target=a.target, poison_rate=a.poison_rate, boost=a.boost, seed=a.seed,
           trigger=DynamicTrigger() if a.trigger == "dynamic" else patch_trigger,
           norm_match=a.norm_match, layout=layout_from(model))
print(f"device={dev} data={a.data} agg={a.agg} f={f}")
if a.mal_epochs:
    cfg["mal_epochs"] = a.mal_epochs
agg_fn = ra if isinstance(ra, (HoGDefense, Probe)) else (ra.aggregate_vectors if ra else None)
hist = run(model, Xtr, ytr, Xte, yte, parts, cfg, aggregate=agg_fn)
if a.out:
    import json
    json.dump(dict(args=vars(a), hist=hist), open(a.out, "w"))
    if isinstance(ra, Probe):
        ra.dump(a.out + ".feat.json")
