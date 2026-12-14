import json

import byzfl
import torch
import torch.nn.functional as F

GROUPS = ["features.0", "features.3", "features.6", "head.1", "head.3"]


def _cos(a, b):
    return F.cosine_similarity(a, b[None], dim=1)


class Probe:
    """Diagnostic aggregator: aggregates with trimmed mean + NNM (undefended trajectory) and records per-client
    features of the RAW updates, with the true attacker label, so we can measure which score separates attackers.
    Features marked 'oracle_' use the backdoor target class, which a real defender would not know."""

    wants_ids = True

    def __init__(self, layout, f, target):
        self.layout, self.f, self.target = layout, f, target
        self.groups = {g: torch.cat([torch.arange(a, b) for k, (a, b) in layout.items() if k.startswith(g)]) for g in GROUPS}
        self.head = torch.cat([self.groups["head.1"], self.groups["head.3"]])
        a, b = layout["head.3.weight"]
        self.tgt_w = torch.arange(a, b).view(-1, 256)[target]  # final-layer weights of the target logit
        self.tgt_b = torch.tensor([layout["head.3.bias"][0] + target])
        self.long, self.rows, self.malicious, self.flagged, self.rnd = {}, [], set(), [], 0

    def attach(self, malicious):
        self.malicious = malicious

    def __call__(self, D, ids):
        n = len(ids)
        med = D.median(0).values
        loo = (D.sum(0)[None] - D) / (n - 1)  # mean of the other clients
        views = {"full": D, "head": D[:, self.head], **{g: D[:, ix] for g, ix in self.groups.items()}}
        feat = {}
        for name, V in views.items():
            feat[f"norm_{name}"] = V.norm(dim=1)
            feat[f"cosmed_{name}"] = 1 - _cos(V, V.median(0).values)
        feat["cosloo_full"] = 1 - F.cosine_similarity(D, loo, dim=1)
        feat["cosloo_head"] = 1 - F.cosine_similarity(D[:, self.head], loo[:, self.head], dim=1)
        feat["dist_med_full"] = (D - med).norm(dim=1)
        H = D[:, self.head]
        for k, i in enumerate(ids):
            self.long[i] = 0.8 * self.long.get(i, torch.zeros_like(H[k])) + 0.2 * H[k]
        L = torch.stack([self.long[i] for i in ids])
        feat["longhog_head"] = 1 - _cos(L, torch.stack(list(self.long.values())).median(0).values)
        feat["oracle_tgt_row_norm"] = D[:, self.tgt_w].norm(dim=1)
        feat["oracle_tgt_bias"] = D[:, self.tgt_b[0]]
        aw, ab = self.layout["head.3.weight"], self.layout["head.3.bias"]
        rown = D[:, aw[0]:aw[1]].view(n, -1, 256).norm(dim=2)  # (n, classes): update size per output row
        bias = D[:, ab[0]:ab[1]]
        for k, i in enumerate(ids):
            self.rows.append(dict(round=self.rnd, client=i, mal=int(i in self.malicious), **{m: float(v[k]) for m, v in feat.items()},
                                  rown=rown[k].tolist(), bias=bias[k].tolist()))
        self.rnd += 1
        self.flagged = []
        agg = byzfl.RobustAggregator({"name": "TrMean", "parameters": {"f": self.f}}, [{"name": "NNM", "parameters": {"f": self.f}}])
        return agg.aggregate_vectors(D)

    def dump(self, path):
        json.dump(self.rows, open(path, "w"))
