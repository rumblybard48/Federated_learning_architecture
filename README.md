# RootGuard: robust federated learning for traffic-sign recognition

Final project code. Ishan Rajesh (2023A7PS0074U), Purab Rihal (2023A7PS0095U). BITS Pilani, Dubai Campus.

A federated learning simulation on GTSRB (20 clients, non-IID). It includes physical sticker backdoors, a dynamic
generator trigger, DBA, an A3FL-style adaptive sticker, generic Byzantine attacks and unreliable (degraded) honest
clients. The RootGuard and RootGuard+ defenses are compared with FedAvg, trimmed mean + NNM, Multi-Krum (both via
ByzFL) and FLTrust. The full write-up is `Final_Report_RootGuard.pdf`; `REPORT.md` holds the raw result tables.

## Where things are

| Path | What it is |
|---|---|
| `fl_robust/defenses/rootguard.py` | **RootGuard** (`RootGuard`), **RootGuard+** (`RootGuardPlus`: trigger search, release check, blur-aware reference), FLTrust, ByzFL baselines, `make_defense()` |
| `fl_robust/attacks/physical.py` | Sticker trigger: random size, position, rotation/mirror, brightness, lighting and noise for every application |
| `fl_robust/attacks/dynamic.py` | **Dynamic backdoor**: `DynamicTrigger`, a fixed random conv generator that gives each image its own 6x6 patch and corner. Options `place='sign'`, `fixed_content`, `strength` give the diagnosis variants |
| `fl_robust/attacks/adaptive.py` | `DBATrigger` (sticker split into 4 pieces, one per attacker) and `AdaptiveSticker` (A3FL-style colours re-optimised every round against the model and an unlearned copy) |
| `fl_robust/attacks/threat.py` | All attack scenarios (`SCENARIOS`), `make_trigger()`, data poisoning with cover samples, layer rescaling helpers |
| `fl_robust/sim/engine.py` | One FL run: client sampling, local training, malicious updates (`craft_attack`: norm matching, defense-aware blending, sign flip, ALIE), evaluation and per-round logging |
| `fl_robust/data/world.py`, `datasets.py` | GTSRB loading, Dirichlet client split, server root set (2% of train) |
| `fl_robust/data/degrade.py` | Blur, down-sampling, darkening and noise for unreliable clients |
| `fl_robust/models/traffic_cnn.py` | The CNN (3 conv + 2 FC, about 629k weights) |
| `scripts/run_v2.py` | Command-line entry point for one experiment |
| `scripts/report.py`, `scripts/report_v3.py` | Result tables from the JSON logs (first half / second half) |
| `scripts/make_final_figures.py`, `make_dynamic_overview.py` | Report figures, drawn from the logs and checked against a recomputation |
| `scripts/second_half_queue.sh` | The resumable queue that produced `results/v3` |
| `results/v2_main`, `v2_sweep`, `v2_abl`, `v3`, `v2_dev` | Per-round JSON logs behind every reported number (`v2_dev` and `*_s100` = development seed) |

Older exploration code (`fl_robust/sim/loop.py`, `defenses/hog.py`, `defenses/probe.py`, `attacks/backdoor.py`,
`scripts/run_experiment.py`) is kept for the record. The final results use `engine.py` and `rootguard.py`.

## How the attacks work

* **Sticker backdoor** (`sl_stop`, `stop_sl`). The attacker pastes a 4-7 px two-colour checker on its own source-class
  images, with a fresh random pose each time, and labels them as the target class. It adds stickered images of other
  classes with their true labels (cover samples) and trains 4 local epochs.
* **Size-matched / defense-aware** (`sl_stop_nm`, `sl_stop_aware`). The update is rescaled per layer to 2x the honest
  median norm, or blended as clean + beta*(poison - clean), using the largest beta that keeps cosine >= 0.6 to the
  attacker's own clean update.
* **Dynamic trigger** (`dyn_stop_nm`). `DynamicTrigger` maps every image to its own patch and picks a corner from the
  image content, so no two poisoned images share a trigger. The diagnosis variants are `dyn_sign_nm` (patch on the
  sign), `dyn_fixed_nm` (fixed content) and `dyn_pale_nm` (low contrast).
* **DBA** (`dba_sl_stop`). Each attacker trains with only its piece of the sticker; the full sticker is used at test time.
* **A3FL-style** (`a3fl_sl_stop`). Every round the attacker unlearns a copy of the global model, then optimises the
  sticker colours with Adam so that both models still flip stickered signs.
* **Unreliable clients** (`unrel_none`, `unrel_sl_stop`, `unrel_sl_stop_hide`). 30% of honest clients have degraded
  cameras. In `_hide` the attackers also degrade their own images.

## RootGuard (per round)

1. The server trains the current model on its clean root set (533 images) to get a reference update g0.
2. Each client update is rescaled layer by layer to the reference's norm in that layer.
3. Trust = max(0, mean over the 5 layers of cos(update, g0)); the result is the trust-weighted average.
4. Immunisation: 5 SGD steps on root images, 30% with random stickers but their correct labels.

RootGuard+ (`rg_ts`, `rg_deg`) adds:

* a per-class trigger search with a sudden-drop rule (a_s > 0.55, concentration >= 0.6), a trigger bank and unlearning;
* a release check that keeps the last clean model if a trigger is still active;
* a reference computed on partly blurred and darkened root images, for unreliable clients.

See `RootGuard.aggregate`, `RootGuard.post_round` and `RootGuardPlus` in `fl_robust/defenses/rootguard.py`.

## Running it

```bash
python -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python scripts/get_data.py        # downloads GTSRB (~330 MB) into data_cache/
python scripts/run_v2.py --scenario stop_sl --defense rootguard --seed 0 --rounds 40 --out results/demo.json
python scripts/run_v2.py --scenario dyn_stop_nm --defense rg_ts --seed 0 --rounds 40 --out results/demo_dyn.json
python scripts/report.py results/v2_main --seeds 0,1,2   # first-half tables from the saved logs
python scripts/report_v3.py                              # second-half tables
python scripts/make_final_figures.py                     # report figures (with a data check)
```

`--scenario`: `none, sl_stop, stop_sl, sl_stop_univ, sl_stop_nm, sl_stop_aware, cross_aware, onoff_aware,
dyn_stop_nm, dyn_sign_nm, dyn_fixed_nm, dyn_pale_nm, dba_sl_stop, a3fl_sl_stop, signflip, alie, labelflip,
unrel_none, unrel_sl_stop, unrel_sl_stop_hide`.

`--defense`: `fedavg, trmean, multikrum, fltrust, rootguard, rg_ts` (RootGuard+ search and release),
`rg_deg` (blur-aware reference), `rg_trust`, `rg_audit` (ablation).

Runs use the GPU if one is available; one 40-round run takes about 2-3 minutes. The first run converts the dataset
to a 32x32 tensor cache (`data_cache/gtsrb32.pt`).
