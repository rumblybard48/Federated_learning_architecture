#!/bin/bash
# Full evaluation queue, sequential (parallel GPU jobs are slower on this machine). Resumable: finished runs are skipped.
cd "$(dirname "$0")/.."
PY=./.venv/Scripts/python.exe
SC="none,sl_stop,stop_sl,sl_stop_univ,sl_stop_nm,sl_stop_aware,dyn_stop_nm,cross_aware,onoff_aware,signflip,alie,labelflip"
$PY scripts/matrix.py --out results/v2_main --scenarios $SC --defenses fedavg,trmean,fltrust,rootguard --seeds 0,1,2 --rounds 40 --parallel 1 > results/q1.log 2>&1
echo "main done $(date +%T)" >> results/queue_progress.txt
$PY scripts/matrix.py --out results/v2_main --scenarios sl_stop,stop_sl,sl_stop_aware,signflip,alie --defenses multikrum --seeds 0,1,2 --rounds 40 --parallel 1 > results/q2.log 2>&1
echo "multikrum done $(date +%T)" >> results/queue_progress.txt
$PY scripts/matrix.py --out results/v2_abl --scenarios sl_stop,stop_sl --defenses rg_trust,rg_audit,rg --seeds 0,1 --rounds 40 --parallel 1 > results/q3.log 2>&1
echo "ablation done $(date +%T)" >> results/queue_progress.txt
for mf in 0.1 0.2 0.3 0.4 0.5; do
  $PY scripts/matrix.py --out results/v2_sweep --scenarios sl_stop --defenses trmean,fltrust,rootguard --seeds 0,1 --rounds 40 --parallel 1 --tag _mf$mf --extra "--mal-frac $mf --f 2" > results/q4_$mf.log 2>&1
done
echo "sweep done $(date +%T)" >> results/queue_progress.txt
