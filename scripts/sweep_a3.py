"""Sweep A3 strength against trmean+NNM. Usage: python scripts/sweep_a3.py [--agg trmean]"""
import argparse
import itertools
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--agg", default="trmean")
p.add_argument("--parallel", type=int, default=3)
a = p.parse_args()

# (poison_rate, boost, mal_epochs)
configs = [(0.3, 1, 2), (0.6, 1, 2), (0.3, 3, 2), (0.3, 1, 6), (0.6, 3, 6)]
jobs = []
for (pr, b, me), seed in itertools.product(configs, (0, 1)):
    out = root / "results" / f"sweep_{a.agg}_p{pr}_b{b}_e{me}_s{seed}.json"
    if out.exists():
        continue
    jobs.append([sys.executable, str(root / "scripts" / "run_experiment.py"), "--data", "gtsrb", "--rounds", "30",
                 "--epochs", "2", "--lr", "0.01", "--alpha", "0.5", "--clients", "20", "--per-round", "10",
                 "--trigger", "dynamic", "--mal-frac", "0.2", "--agg", a.agg, "--poison-rate", str(pr),
                 "--boost", str(b), "--mal-epochs", str(me), "--seed", str(seed), "--out", str(out)])

running = []
while jobs or running:
    while jobs and len(running) < a.parallel:
        running.append(subprocess.Popen(jobs.pop(0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    running = [r for r in running if r.poll() is None]
    if running:
        running[0].wait()
print("done")
