#!/bin/bash
# usage: calib.sh <name> <scenario> '<override json>' <defense> [extra args]
cd "$(dirname "$0")/.."
n=$1; sc=$2; ov=$3; d=$4; shift 4
f=results/v2_dev/calib_${n}_${d}.json
[ -f "$f" ] || ./.venv/Scripts/python.exe scripts/run_v2.py --scenario $sc --defense $d --seed 100 --rounds 50 --override "$ov" --out $f "$@" > /dev/null 2>&1
