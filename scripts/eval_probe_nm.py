"""Norm-matched attackers (per-layer), probe features + ASR vs trmean+NNM. Usage: python scripts/eval_probe_nm.py"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "probe"
CFGS = {  # trigger, poison rate, attacker epochs
    "a3_nm_e6": ("dynamic", 0.6, 6), "a3_nm_e2": ("dynamic", 0.6, 2),
    "fixed_nm_e6": ("fixed", 0.6, 6), "fixed_nm_e2": ("fixed", 0.6, 2)}
jobs = []
for seed in (0, 1):
    for name, (trig, pr, me) in CFGS.items():
        out = root / "results" / f"{PREFIX}_{name}_s{seed}.json"
        if not out.exists():
            jobs.append([sys.executable, str(root / "scripts" / "run_experiment.py"), "--data", "gtsrb", "--rounds", "30",
                         "--epochs", "2", "--lr", "0.01", "--alpha", "0.5", "--clients", "20", "--per-round", "10",
                         "--trigger", trig, "--agg", "probe", "--mal-frac", "0.2", "--poison-rate", str(pr),
                         "--boost", "1", "--mal-epochs", str(me), "--norm-match", "layer", "--seed", str(seed),
                         "--out", str(out)])
running = []
while jobs or running:
    while jobs and len(running) < 3:
        running.append(subprocess.Popen(jobs.pop(0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    running = [r for r in running if r.poll() is None]
    if running:
        running[0].wait()
print("done")
