"""Second-half result tables from results/v3 (and, for unchanged configurations, results/v2_main).
Every number comes from the logs: last-10-round mean per run, then mean +- std over seeds; peaks are the worst round.
python scripts/report_v3.py [--seeds 0,1,2]"""
import argparse
import glob
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--seeds", default="0,1,2")
p.add_argument("--dirs", default="results/v3,results/v2_main")
a = p.parse_args()
SEEDS = set(a.seeds.split(","))
DEFS = ["fedavg", "trmean", "multikrum", "fltrust", "rootguard", "rg_ts", "rg_deg", "rg_hist", "rg_dh", "rg_v2"]
NAME = {"fedavg": "No defense", "trmean": "Trimmed mean", "multikrum": "Multi-Krum", "fltrust": "FLTrust",
        "rootguard": "RootGuard", "rg_ts": "RootGuard + search", "rg_deg": "RootGuard + blur-aware ref",
        "rg_hist": "RootGuard + history", "rg_dh": "RootGuard + blur-aware ref + history", "rg_v2": "RootGuard v2"}

runs = defaultdict(dict)  # (def, scen) -> seed -> hist   (results/v3 wins over v2_main)
for d in reversed(a.dirs.split(",")):
    for f in glob.glob(f"{d}/*.json"):
        m = re.match(r"(%s)_(.+)_s(\d+)\.json$" % "|".join(sorted(DEFS, key=len, reverse=True)), Path(f).name)
        if m and m.group(3) in SEEDS:
            try:
                runs[(m.group(1), m.group(2))][m.group(3)] = json.load(open(f))["hist"]
            except (json.JSONDecodeError, KeyError):
                pass


def stat(df, sc, key, how="last10"):
    v = []
    for H in runs.get((df, sc), {}).values():
        xs = [h[key] for h in H if h.get(key) is not None]
        if not xs:
            continue
        v.append(st.mean(xs[-10:]) if how == "last10" else max(xs) if how == "peak" else st.mean(xs))
    if not v:
        return None
    return st.mean(v), (st.pstdev(v) if len(v) > 1 else 0.0), len(v)


def fmt(x, pct=True):
    if x is None:
        return "-"
    m, s, n = x
    k = 100 if pct else 1
    return f"{m * k:.0f}+-{s * k:.0f}" if pct else f"{m:.2f}+-{s:.2f}"


def table(title, scen, defs, key, how="last10", pct=True):
    print(f"\n### {title}\n")
    print("| scenario | " + " | ".join(NAME[d] for d in defs) + " |")
    print("|---|" + "---|" * len(defs))
    for sc in scen:
        print(f"| {sc} | " + " | ".join(fmt(stat(d, sc, key, how), pct) for d in defs) + " |")


print(f"(seeds {a.seeds}; value = last-10-round mean per run, then mean+-std over runs)")
diag = ["dyn_stop_nm", "dyn_sign_nm", "dyn_fixed_nm", "dyn_pale_nm"]
table("A. Dynamic-trigger diagnosis: attack success %", diag, ["fedavg", "rootguard"], "asr")
ts = ["none", "sl_stop", "stop_sl", "sl_stop_aware", "dyn_stop_nm", "dba_sl_stop", "a3fl_sl_stop"]
table("B. Trigger search + release check: attack success % (training model)", ts, ["rootguard", "rg_ts"], "asr")
table("B. ... attack success % of the RELEASED model", ts, ["rg_ts"], "rel_asr")
table("B. ... PEAK attack success over rounds (training model)", ts, ["rootguard", "rg_ts"], "asr", "peak")
table("B. ... PEAK attack success of the RELEASED model", ts, ["rg_ts"], "rel_asr", "peak")
table("B. ... clean accuracy %", ts, ["rootguard", "rg_ts"], "acc")
table("B. ... share of rounds whose model passed the release check (all rounds)", ts, ["rg_ts"], "rel_ok", "mean")
new = ["dba_sl_stop", "a3fl_sl_stop"]
table("C. New attacks: attack success %", new, ["fedavg", "trmean", "fltrust", "rootguard", "rg_ts"], "asr")
table("C. ... clean accuracy %", new, ["fedavg", "trmean", "fltrust", "rootguard", "rg_ts"], "acc")
un = ["unrel_none", "unrel_sl_stop", "unrel_sl_stop_hide"]
udefs = ["fedavg", "trmean", "rootguard", "rg_deg"]
table("D. Unreliable clients: clean accuracy %", un, udefs, "acc")
table("D. ... accuracy on DEGRADED test images %", un, udefs, "acc_deg")
table("D. ... attack success %", un, udefs, "asr")
table("D. ... mean trust, unreliable honest clients (all rounds)", un, ["rootguard", "rg_deg"], "t_unrel", "mean", False)
table("D. ... mean trust, clean honest clients (all rounds)", un, ["rootguard", "rg_deg"], "t_clean", "mean", False)
table("D. ... mean trust, attackers (all rounds)", un, ["rootguard", "rg_deg"], "t_mal", "mean", False)

print("\n### Trigger search findings (rg_ts): rounds with a reported trigger / searches, and flagged source->target pairs\n")
for sc in ts:
    for sd, H in sorted(runs.get(("rg_ts", sc), {}).items()):
        srch = [h for h in H if "found" in h]
        hits = [h for h in srch if h["found"]]
        pairs = ", ".join(f"r{h['round']}:{f[0]}->{f[1]}" for h in hits for f in h["found"])
        print(f"- {sc} s{sd}: {len(hits)}/{len(srch)} rounds flagged; source->target {pairs or '-'}")
