#!/usr/bin/env bash
# Second calibration round on development seed 100 only (source-specific search, trigger-based release check,
# looser history threshold). Output tagged _d3 so the first round stays on disk.
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python; OUT=results/v3
r() { f=$OUT/$2_$1$3_s100.json; [ -s "$f" ] && return; echo "$(date +%H:%M:%S) $2 $1$3" >> $OUT/progress.txt
      $PY scripts/run_v2.py --scenario $1 --defense $2 --seed 100 --rounds 40 --out "$f" --def-kw "$4" > "${f%.json}.log" 2>&1; }
for sc in stop_sl sl_stop dyn_stop_nm none; do r $sc rg_ts _d3 '{}'; done


echo "$(date +%H:%M:%S) dev3 done" >> $OUT/progress.txt
