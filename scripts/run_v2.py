"""python scripts/run_v2.py --scenario sl_stop --defense fedavg --seed 0 [--rounds 60] [--out results/v2/x.json]"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import torch

torch.backends.cudnn.benchmark = False

from fl_robust.data.world import build_world
from fl_robust.defenses.rootguard import make_defense
from fl_robust.sim.engine import run

p = argparse.ArgumentParser()
p.add_argument("--scenario", default="none")
p.add_argument("--defense", default="fedavg")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--rounds", type=int, default=60)
p.add_argument("--lr", type=float, default=0.03)
p.add_argument("--epochs", type=int, default=2)
p.add_argument("--bs", type=int, default=128)
p.add_argument("--mal-frac", type=float, default=0.3)
p.add_argument("--per-round", type=int, default=10)
p.add_argument("--alpha", type=float, default=0.5)
p.add_argument("--override", default="{}", help="JSON merged into the scenario dict (tuning/sweeps)")
p.add_argument("--f", type=int, default=None, help="trim count the defender assumes (default: true attackers/round)")
p.add_argument("--def-kw", default="{}", help="JSON kwargs for RootGuard")
p.add_argument("--out", default=None)
a = p.parse_args()

t0 = time.time()
world = build_world(a.seed, alpha=a.alpha, device="cuda" if torch.cuda.is_available() else "cpu")
f = a.f if a.f is not None else max(1, int(a.mal_frac * a.per_round))
from fl_robust.attacks.threat import SCENARIOS
scen = {**SCENARIOS[a.scenario], **json.loads(a.override)}
hist = run(world, scen, make_defense(a.defense, f, **json.loads(a.def_kw)), a.seed, rounds=a.rounds, per_round=a.per_round, epochs=a.epochs,
           lr=a.lr, bs=a.bs, mal_frac=a.mal_frac, log=lambda s: print(s, flush=True))
print(f"done in {time.time() - t0:.0f}s")
if a.out:
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(dict(args=vars(a), hist=hist), open(a.out, "w"))
