"""Defense ablation. Usage: python scripts/eval_defense.py [--parallel 3]"""
import argparse
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--parallel", type=int, default=3)
a = p.parse_args()

STRONG = ["--poison-rate", "0.6", "--boost", "3", "--mal-epochs", "6"]
runs = []  # (name, extra args)
for seed in (0, 1):
    for trig in ("dynamic", "fixed"):
        for agg in ("clip", "hog"):
            runs.append((f"def_{trig}_{agg}_s{seed}", ["--trigger", trig, "--agg", agg, "--mal-frac", "0.2", *STRONG, "--seed", str(seed)]))
    runs.append((f"def_fixed_trmean_s{seed}", ["--trigger", "fixed", "--agg", "trmean", "--mal-frac", "0.2", *STRONG, "--seed", str(seed)]))
    runs.append((f"def_noattack_hog_s{seed}", ["--trigger", "dynamic", "--agg", "hog", "--mal-frac", "0", "--seed", str(seed)]))

jobs = []
for name, extra in runs:
    out = root / "results" / f"{name}.json"
    if not out.exists():
        jobs.append([sys.executable, str(root / "scripts" / "run_experiment.py"), "--data", "gtsrb", "--rounds", "30",
                     "--epochs", "2", "--lr", "0.01", "--alpha", "0.5", "--clients", "20", "--per-round", "10",
                     *extra, "--out", str(out)])
running = []
while jobs or running:
    while jobs and len(running) < a.parallel:
        running.append(subprocess.Popen(jobs.pop(0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    running = [r for r in running if r.poll() is None]
    if running:
        running[0].wait()
print("done")
