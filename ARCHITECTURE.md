# Robust FL against (Dynamic) Backdoor Attacks — Architecture Outline

Status: design only. No code has been written or run yet.

## 1. What the five papers in this folder actually give us

| Paper | What it is | Role in the project |
|---|---|---|
| ByzFL (EPFL, 2505.24802) | PyTorch/NumPy library: robust aggregators (MultiKrum, geometric median, coord-median, trimmed mean, MeanAroundMedian, MDA, CenteredClipping), pre-aggregators (NNM, bucketing), Byzantine attacks (SignFlip, LabelFlip, IPM, ALIE + optimized variants), `DataDistributor` for IID/non-IID, JSON-config benchmark | **Base framework** |
| MUD-HoG (Gupta et al., 2208.10273) | Server-side detection using long/short history of gradients (cosine/Euclidean distance + DBSCAN/K-means). Separates malicious from *unreliable* clients; tolerates up to 47.5% malicious. Code: github.com/LabSAINT/MUD-HoG_Federated_Learning | **Detector component** (history features, malicious-vs-unreliable split) |
| Dynamic Backdoor Assessment (Raj & Gupta, CINS 2024) | Input-dependent trigger backdoor in FL on MNIST/CIFAR-10, IID + Dirichlet non-IID. Baselines tested: FedAvg, Median, Trimmed Mean, FoolsGold. Reports ~84% backdoor success on MNIST. Evaluation-only: no new defense | **Threat model + attack spec** |
| Traffic Sign Recognition w/ Optimized FL in IoV (Lian et al., IoT-J 2024) | FedAvg-style TSR with top-k-style model sparsification and Adam local training | **Task/domain reference**; sparsification interacts with defenses (see 5.4) |
| RFedLR (NeurIPS 2025) | Robust LoRA federated fine-tuning against **label noise** | **Mostly not applicable.** Label noise is not backdoor. Keep only as optional idea (importance-weighted aggregation); don't build on it |

Gaps the papers leave (this is where the project's contribution is):
- **ByzFL has no backdoor attacks.** Its attacks are update-space Byzantine attacks plus label flipping. We must add data-level backdoors.
- **MUD-HoG explicitly excludes backdoor attacks** (stated in its related-work section). Its detector was not validated against them, so don't assume it works.
- **The dynamic-backdoor paper only attacks**, and only against basic defenses. There is no published defense baseline to beat; we create one.
- I did not find a dataset name for the TSR paper in the extracted text. Pick the dataset yourself (see 3).

## 2. Framework decision

**Build on ByzFL.** Reasons: modular aggregator/attack split, PyTorch-native, config-driven reproducibility, existing non-IID partitioner, and robust aggregation is its core.
Caveats:
- It is a research simulator (single process), not a deployment stack. Fine for this project.
- **Verified (byzfl 0.0.11): use it as a library, not as the training loop.** Its `Client` resolves the model by name from a fixed `models` module, fixes the optimizer, and trains in single-batch steps, and its attacks operate on update vectors only. So we run our own client/server loop (`fl_robust/sim/loop.py`) and call ByzFL's `RobustAggregator` (aggregators + NNM/bucketing pre-aggregators) and its vector attacks (SignFlip/ALIE/IPM) as functions. That works: `RobustAggregator(...).aggregate_vectors(tensor[n,d])`.
- Flower is the alternative if you later want a deployable system; not needed for evaluation.

## 3. Dataset (decision needed)

"Traffic-oriented" is ambiguous. Two valid readings:
- **A. Traffic signs (recommended default):** GTSRB (43 classes, images). Matches the TSR paper and the image-trigger dynamic backdoor paper directly. Natural backdoor story: stop sign + trigger → speed-limit.
- **B. Network traffic (IDS):** CIC-IDS2017 / ToN-IoT / Edge-IIoTset (tabular flows). Triggers become feature-pattern perturbations; "dynamic" trigger means flow-conditioned feature perturbation. Different model (MLP/1D-CNN), different attack code.

The architecture below is dataset-agnostic except the trigger module (4.2) and the model (4.1). Plan assumes A.

## 4. Architecture

```
                 ┌────────────────────── Experiment config (JSON) ──────────────────────┐
                 │ dataset, partition (Dirichlet α), #clients, %malicious, attack, defense│
                 └───────────────────────────────┬──────────────────────────────────────┘
                                                 │
 ┌──────────── Data layer ───────────┐   ┌────────▼─────────┐        ┌────────── Server ───────────────────────┐
 │ GTSRB loader, DataDistributor     │──▶│ Client simulator │──Δθ_i─▶│ 1. Update sanitization (clip, NNM)      │
 │ (IID / Dirichlet non-IID)         │   │ honest | attacker│        │ 2. Anomaly scoring (HoG, layer-wise)    │
 │ server probe set (small, clean)   │   │ | unreliable     │        │ 3. Robust aggregation                   │
 └───────────────────────────────────┘   └──────────────────┘        │ 4. Post-aggregation backdoor audit      │
                                                                      │ 5. Reputation/quarantine state          │
                                                                      └──────────────────┬──────────────────────┘
                                                                                         │ global θ_t
                                                              ┌──────────────────────────▼───────────────────┐
                                                              │ Evaluation: clean acc, ASR, detection P/R/F1 │
                                                              └──────────────────────────────────────────────┘
```

### 4.1 Model and training
- Small CNN (baseline) and ResNet-18 (matches the dynamic backdoor paper). FedAvg local SGD/Adam, 5–10 local epochs, partial participation.
- Keep updates as flat vectors plus a per-layer index so defenses can look at the classifier head and early/late layers separately.

### 4.2 Attack suite (the "red team"), ordered by strength
| ID | Attack | Notes |
|---|---|---|
| A0 | Untargeted Byzantine: SignFlip, ALIE, IPM (from ByzFL) | Sanity baseline; defenses should already handle these |
| A1 | Fixed-trigger BadNets patch | Classical; the reference "easy" backdoor |
| A2 | Distributed backdoor (DBA): trigger split across attackers | Evades per-client outlier tests |
| A3 | **Dynamic / input-conditioned trigger**: small generator network maps each image to its own trigger; trained jointly with the poisoned local model. (Paper 3 describes dynamic triggers but I did not see its generator details; this follows the input-aware dynamic backdoor line of work. Verify against the paper's Fig. 3 when implementing.) | Breaks defenses that reverse-engineer a single trigger |
| A4 | Model replacement / boosting (scale poisoned update by γ) | Strong but norm-detectable |
| A5 | Constrained/stealthy: boosted + norm-bounded, or projected onto low-importance parameters (Neurotoxin-style) | Targets clipping and distance-based filters |
| A6 | **Adaptive attacker vs. our defense**: attacker knows the detector and adds a loss term to stay close (cosine/norm) to the benign mean and to historical updates | Mandatory. Defense results without this are not credible |
| A7 | Slow-drip / on-off: attack only in some rounds, or join late | Targets history-based detectors like HoG |
| A8 | Mixed population: backdoor attackers + unreliable (low-quality data) clients | Reuses MUD-HoG's unreliable-client confound; tests false positives |

Sweeps: attacker fraction {5,10,20,30,40}%, Dirichlet α {0.1,0.5,1.0, IID}, poison rate, trigger size, attack start round.

### 4.3 Defense pipeline (the "blue team"), layered
1. **Sanitization:** per-layer norm clipping, then NNM pre-aggregation (ByzFL). Cheap; kills A4 and blunts A5.
2. **History-based anomaly scoring (adapted from MUD-HoG):** long and short history of each client's gradients; cosine distance to the median short-HoG; cluster with DBSCAN/K-means. *Extension required:* compute these on the **last layers / classifier head** separately, since backdoor signal is concentrated there and is diluted in the full-vector cosine. Output: a score per client, plus a malicious/unreliable/normal label.
3. **Robust aggregation:** MultiKrum or trimmed mean over the clients that survive step 2, weighted by trust score rather than hard-dropped (hard drops hurt non-IID honest clients).
4. **Post-aggregation backdoor audit (server probe set):** small clean server-held set. Test the candidate global model with trigger-agnostic checks: activation clustering on the penultimate layer, and sensitivity of predictions to a *learned universal perturbation* (not a fixed trigger). If the audit fails, roll back to the last good model and raise quarantine on the round's contributors. Because A3 triggers vary per input, avoid defenses whose premise is "one trigger per target class".
5. **Reputation/quarantine:** exponential-moving-average trust per client across rounds; repeated low trust → excluded for N rounds. Feeds back into step 3 weights.
6. **Optional hardening:** small calibrated Gaussian noise on the aggregate (cheap certified-style smoothing); trade accuracy for robustness, report the curve.

### 4.4 Evaluation protocol
- Metrics: clean accuracy, **attack success rate (ASR)** on triggered test set (excluding target class), detection precision/recall/F1 per round, backdoor persistence after attackers stop (rounds until ASR drops), rounds-to-converge, compute/communication overhead.
- Baselines: FedAvg, Median, Trimmed Mean, MultiKrum, FoolsGold (as in paper 3), MUD-HoG as-is, then each added defense layer (ablation).
- Report mean ± std over ≥3 seeds. Include the adaptive attacker (A6) in every headline table.
- Success criterion (suggested, adjust): ASR < 10% with clean accuracy within ~2 points of attack-free FedAvg at 20–30% attackers, non-IID α=0.5, including under A6.

### 4.5 Interaction with sparsification (from the TSR paper)
If clients send top-k sparse updates, (a) distance/cosine features shrink and get noisier, (b) attackers can pick *which* coordinates to send. Treat sparsification as an experimental axis, not a default: run dense first, then sparse, and measure defense degradation.

## 5. Proposed repo layout
```
fl_robust/
  configs/            # JSON experiment files
  data/               # gtsrb loader, partitioner
  models/             # cnn, resnet18
  attacks/            # byz (wrap ByzFL), backdoor_fixed, dba, dynamic_trigger, replacement, adaptive
  defenses/           # sanitize, hog_scoring, aggregate, audit, reputation
  sim/                # client, server, round loop (ByzFL-based)
  eval/               # metrics, plots, tables
  scripts/            # run_experiment, sweep
```

## 6. Milestones
1. Install ByzFL, reproduce a no-attack GTSRB run; confirm API fit (decide ByzFL vs. plain-PyTorch fallback).
2. Implement A0–A2; reproduce "FedAvg/Median/TrimmedMean are weak vs. backdoor" as the baseline.
3. Implement A3 dynamic trigger; confirm it reaches high ASR against paper-3 baselines.
4. Defense layers 1→5 incrementally with ablations.
5. Adaptive attacker A6/A7; iterate on the defense until it either holds or the failure mode is documented.
6. Final sweeps, tables, write-up.

## 7. Honest risks
- Update-space detection of backdoors under strong non-IID is an open problem; expect trade-offs, not a clean win. Document where it breaks.
- Dynamic triggers may only be partly detectable at update level; the server probe set (step 4) assumes the server can hold clean data, a real assumption to state in the threat model.
- The dynamic-backdoor paper's reported numbers come from a short evaluation (MNIST/CIFAR-10); don't expect them to transfer to GTSRB unchanged.

## 8. Findings so far (GTSRB 32x32 via HF mirror tanganke/gtsrb, SmallCNN, 20 clients, 10/round, Dirichlet α=0.5, 20% attackers, 30 rounds, 2 seeds; small-sample, treat as directional)

Attacks (target = class 14, stop sign):
- Fixed patch and dynamic (A3) triggers both reach ~74% ASR vs plain mean. Plain A3 (poison 0.3, boost 1) is mostly stopped by trimmed mean + NNM (3%); strong A3 (poison 0.6, boost 3, 6 attacker epochs) gets ~77%.
- Per-layer norm clipping alone cuts strong A3 77% -> 11% and strong fixed 69% -> 29%: the strong attacks are norm-detectable. Update norm separates them with AUC ~1.0.
- **Norm-matched attacker** (rescales its update per layer to the honest median norm; oracle assumption): 62-83% ASR vs trimmed mean + NNM, norm AUC ~0.47. Clipping no longer helps. This is the attack the defense must be judged on.

Detector v1 (clip + head-cosine HoG): failed. Recall ~2%, 9% honest clients flagged, no ASR gain over clipping alone. Reason (probe, AUC within round): cosine on the classifier head is ~chance, and the long-history head score had attackers on the wrong side.

Feature separability of norm-matched attackers (AUC; dynamic/fixed x 2 or 6 attacker epochs):
- Cosine-to-median on conv layers: 0.93/0.87 (2 epochs, first conv); at 6 epochs 0.83 (dynamic) but 0.57 (fixed).
- Target-agnostic final-layer row concentration (top-1 row share): 0.89/0.86 at 2 epochs; 0.43 (dynamic) / 0.69 (fixed) at 6 epochs.
- Oracle target-row norm (needs the target class): 0.97-1.00 everywhere. Coalition row-agreement and peer-z features are weak (0.5-0.66).
- No single non-oracle feature separates all four cases. Best per-case: dynamic/6 -> conv1 cosine; fixed/6 -> row concentration (~0.7).

Implications: the server needs a combination of layer-wise cosine + row concentration, or a way to discover the target class (e.g. the clean server probe set, layer 4). Not yet built or end-to-end tested.
