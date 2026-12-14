#!/usr/bin/env bash
# Second-half experiment queue. Resumable: a run whose JSON already exists is skipped. Sequential (one GPU).
# usage: bash scripts/second_half_queue.sh <phase>     phases: dev | main
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python
OUT=results/v3
mkdir -p $OUT
run() {  # run <scenario> <defense> <seed> [extra args...]
  local sc=$1 df=$2 sd=$3; shift 3
  local tag=${TAG:-}
  local f=$OUT/${df}_${sc}${tag}_s${sd}.json
  [ -s "$f" ] && return
  echo "$(date +%H:%M:%S) $df $sc$tag s$sd" >> $OUT/progress.txt
  $PY scripts/run_v2.py --scenario $sc --defense $df --seed $sd --rounds 40 --out "$f" "$@" > "${f%.json}.log" 2>&1
}
if [ "$1" = dev ]; then
  run sl_stop rootguard 0                                   # determinism check vs results/v2_main
  for sc in none dyn_stop_nm stop_sl; do run $sc rg_ts 100; done   # search + release score (rel_tau=1: log only)
  for df in rootguard rg_deg rg_hist; do run unrel_sl_stop $df 100; done
  run unrel_none rootguard 100
fi
if [ "$1" = main ]; then
  for sd in 0 1; do for sc in dyn_sign_nm dyn_fixed_nm dyn_pale_nm; do for df in fedavg rootguard; do run $sc $df $sd; done; done; done
  for sd in 0 1 2; do for sc in none dyn_stop_nm stop_sl sl_stop sl_stop_aware; do run $sc rg_ts $sd; done; done
  for sd in 0 1 2; do for sc in dba_sl_stop a3fl_sl_stop; do for df in fedavg trmean fltrust rootguard; do run $sc $df $sd; done
                                                       run $sc rg_ts $sd; done; done
  for sd in 0 1 2; do for sc in unrel_none unrel_sl_stop unrel_sl_stop_hide; do for df in fedavg trmean rootguard rg_deg; do run $sc $df $sd; done; done; done
fi
echo "$(date +%H:%M:%S) phase $1 done" >> $OUT/progress.txt
