import byzfl
import torch
import torch.nn.functional as F


def layout_from(model):
    """name -> (start, end) slice into the flat parameter vector."""
    out, i = {}, 0
    for n, p in model.named_parameters():
        out[n] = (i, i + p.numel())
        i += p.numel()
    return out


def _rz(x):
    """Robust z-score (median/MAD) within the current round."""
    med = x.median()
    return (x - med) / (1.4826 * (x - med).abs().median() + 1e-3)


class HoGDefense:
    """Defense layers 1-3 + 5 of ARCHITECTURE.md.
      1. per-layer norm clipping to clip_mult x the round's median layer norm
      2. history-of-gradients scoring on the classifier head (MUD-HoG idea, adapted): cosine distance of each
         client's current head update (short) and its EMA head history (long) to the round / population median
      3. flagged clients are dropped, the rest go through trimmed mean + NNM (ByzFL) with the full f kept
      5. per-client reputation: EMA of past flags is added to the score
    use_hog=False gives the clip-only ablation (layer 1 + robust aggregation)."""

    wants_ids = True

    def __init__(self, layout, f, use_hog=True, clip_mult=1.5, z_thr=2.0, decay=0.8, rep_decay=0.7, rep_weight=2.0):
        head = [v for k, v in layout.items() if k.startswith("head.")]
        self.head_idx = torch.cat([torch.arange(a, b) for a, b in head])
        self.layout, self.f, self.use_hog = layout, f, use_hog
        self.clip_mult, self.z_thr, self.decay = clip_mult, z_thr, decay
        self.rep_decay, self.rep_weight = rep_decay, rep_weight
        self.long, self.rep = {}, {}
        self.flagged = []

    def _clip(self, D):
        D = D.clone()
        for a, b in self.layout.values():
            n = D[:, a:b].norm(dim=1)
            tau = self.clip_mult * n.median()
            D[:, a:b] *= (tau / (n + 1e-12)).clamp(max=1.0)[:, None]
        return D

    def __call__(self, D, ids):
        D = self._clip(D)
        flags = torch.zeros(len(ids), dtype=torch.bool)
        if self.use_hog:
            H = D[:, self.head_idx]
            s_short = 1 - F.cosine_similarity(H, H.median(0).values[None], dim=1)
            for k, i in enumerate(ids):
                self.long[i] = self.decay * self.long.get(i, torch.zeros_like(H[k])) + (1 - self.decay) * H[k]
            L = torch.stack([self.long[i] for i in ids])
            Lmed = torch.stack(list(self.long.values())).median(0).values
            s_long = 1 - F.cosine_similarity(L, Lmed[None], dim=1)
            rep = torch.tensor([self.rep.get(i, 0.0) for i in ids])
            z = (_rz(s_short) + _rz(s_long)) / 2 + self.rep_weight * rep
            flags = z > self.z_thr
            for k, i in enumerate(ids):
                self.rep[i] = self.rep_decay * self.rep.get(i, 0.0) + (1 - self.rep_decay) * float(flags[k])
        keep = ~flags
        if keep.sum() < 3:
            keep[:] = True
            flags[:] = False
        self.flagged = [i for i, fl in zip(ids, flags) if fl]
        Dk = D[keep]
        f = min(self.f, (len(Dk) - 1) // 2)
        agg = byzfl.RobustAggregator({"name": "TrMean", "parameters": {"f": f}}, [{"name": "NNM", "parameters": {"f": f}}])
        return agg.aggregate_vectors(Dk)
