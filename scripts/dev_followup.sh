#!/bin/bash
# waits for the main queue to finish, then runs the dev-seed comparison of the candidate fixes
cd "$(dirname "$0")/.."
until grep -q "sweep done" results/queue_progress.txt 2>/dev/null; do sleep 30; done
./.venv/Scripts/python.exe scripts/matrix.py --out results/v2_dev --scenarios dyn_stop_nm,sl_stop_aware,stop_sl,none --defenses trmean,rootguard,rootguard_b,rootguard_tm_b --seeds 100 --rounds 40 --parallel 1 --tag _v2 > results/dev_v2.log 2>&1
echo "dev v2 done $(date +%T)" >> results/queue_progress.txt
