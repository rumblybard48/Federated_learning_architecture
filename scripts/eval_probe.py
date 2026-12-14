"""Collect per-client features on 4 attack configs x 2 seeds. Usage: python scripts/eval_probe.py"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
CFGS = {  # trigger, poison rate, boost, attacker epochs
    "a3_strong": ("dynamic", 0.6, 3, 6), "a3_stealth": ("dynamic", 0.6, 1, 6),
    "fixed_strong": ("fixed", 0.6, 3, 6), "fixed_stealth": ("fixed", 0.6, 1, 6)}
jobs = []
for seed in (0, 1):
    for name, (trig, pr, b, me) in CFGS.items():
        out = root / "results" / f"probe_{name}_s{seed}.json"
        if not out.exists():
            jobs.append([sys.executable, str(root / "scripts" / "run_experiment.py"), "--data", "gtsrb", "--rounds", "30",
                         "--epochs", "2", "--lr", "0.01", "--alpha", "0.5", "--clients", "20", "--per-round", "10",
                         "--trigger", trig, "--agg", "probe", "--mal-frac", "0.2", "--poison-rate", str(pr),
                         "--boost", str(b), "--mal-epochs", str(me), "--seed", str(seed), "--out", str(out)])
running = []
while jobs or running:
    while jobs and len(running) < 3:
        running.append(subprocess.Popen(jobs.pop(0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    running = [r for r in running if r.poll() is None]
    if running:
        running[0].wait()
print("done")
