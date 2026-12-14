"""Markdown table of the dev-seed (100) comparison of candidate fixes (files results/v2_dev/*_v2_s100.json)."""
import glob, json, re, statistics as st
rows = []
for f in glob.glob("results/v2_dev/*_v2_s100.json"):
    m = re.match(r"(rootguard_tm_b|rootguard_b|rootguard|trmean)_(.+)_v2_s100\.json", f.replace("\\", "/").split("/")[-1])
    if m:
        H = json.load(open(f))["hist"]; L = H[-10:]; g = lambda k: st.mean(h[k] for h in L) * 100
        rows.append((m.group(2), m.group(1), g("acc"), g("asr"), max(h["asr"] for h in H) * 100))
print("| scenario | defense | clean acc % | ASR % | peak ASR % |\n|---|---|---|---|---|")
for r in sorted(rows):
    print(f"| {r[0]} | {r[1]} | {r[2]:.0f} | {r[3]:.0f} | {r[4]:.0f} |")
