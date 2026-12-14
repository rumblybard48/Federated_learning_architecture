"""Run scenario x defense x seed jobs, skipping finished ones.
python scripts/matrix.py --out results/v2 --scenarios a,b --defenses x,y --seeds 0,1,2 --parallel 6 [--rounds 60]"""
import argparse
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--out", required=True)
p.add_argument("--scenarios", required=True)
p.add_argument("--defenses", required=True)
p.add_argument("--seeds", default="0,1,2")
p.add_argument("--parallel", type=int, default=5)
p.add_argument("--rounds", type=int, default=60)
p.add_argument("--extra", default="", help="extra args for run_v2.py, e.g. '--mal-frac 0.3'")
p.add_argument("--tag", default="")
a = p.parse_args()

out = root / a.out
out.mkdir(parents=True, exist_ok=True)
jobs = []
for s in a.seeds.split(","):
    for sc in a.scenarios.split(","):
        for d in a.defenses.split(","):
            f = out / f"{d}_{sc}{a.tag}_s{s}.json"
            if not f.exists():
                jobs.append([sys.executable, str(root / "scripts" / "run_v2.py"), "--scenario", sc, "--defense", d,
                             "--seed", s, "--rounds", str(a.rounds), "--out", str(f), *a.extra.split()])
print(len(jobs), "jobs", flush=True)
running = []
while jobs or running:
    while jobs and len(running) < a.parallel:
        running.append(subprocess.Popen(jobs.pop(0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    running = [r for r in running if r.poll() is None]
    if running:
        running[0].wait()
print("done")
