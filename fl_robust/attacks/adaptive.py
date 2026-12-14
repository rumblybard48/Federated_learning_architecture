"""Second-half attacks.

DBATrigger      - Distributed backdoor (Xie et al., ICLR 2020) on our sticker: the global 2x2 checker sticker is split
                  into 4 one-cell pieces; each attacker trains only with its own piece (the other cells are transparent),
                  and the FULL sticker is used at test time.
AdaptiveSticker - A3FL-style trigger (simplified from Zhang et al., NeurIPS 2023): the colluding attackers re-optimise
                  the colours of a 3x3 sticker every round against the CURRENT global model, and also against a copy of it
                  that was briefly trained to IGNORE the sticker (a stand-in for the defender's unlearning), so the
                  trigger stays effective after immunisation. Physical pose randomisation is kept during optimisation.
"""
import copy

import torch
import torch.nn.functional as F
from torch.nn.utils import vector_to_parameters

from fl_robust.attacks.physical import apply_sticker, checker


class DBATrigger:
    def __init__(self):
        self.full = checker()
        self.pieces = []
        for k in range(4):
            p = torch.full_like(self.full, float("nan"))
            i, j = divmod(k, 2)
            p[i, j] = self.full[i, j]
            self.pieces.append(p)

    def __call__(self, X):  # global trigger (evaluation)
        return apply_sticker(X, self.full)

    def local(self, client):
        piece = self.pieces[client % 4]
        return lambda X: apply_sticker(X, piece)


class AdaptiveSticker:
    def __init__(self, k=3, steps=30, lr=0.1, unlearn_steps=5, seed=0):
        g = torch.Generator().manual_seed(seed)
        self.logit = (torch.randn(k, k, 3, generator=g) * 2.0)
        self.steps, self.lr, self.unlearn_steps = steps, lr, unlearn_steps

    @property
    def design(self):
        return torch.sigmoid(self.logit)

    def __call__(self, X):
        return apply_sticker(X, self.design.to(X.device))

    def adapt(self, ctx, theta, source, target):
        """One optimisation of the shared sticker before this round's poisoned training."""
        w, dev = ctx.world, ctx.dev
        pool = w.by_class[source]
        X = w.Xtr[pool[torch.randint(len(pool), (256,), device=dev)]]
        m = copy.deepcopy(ctx.work)
        vector_to_parameters(theta.clone(), m.parameters())
        m.eval().requires_grad_(False)
        # defender stand-in: a copy that learned "sticker means nothing" on the attacker's own source photos
        mu = copy.deepcopy(m).train().requires_grad_(True)
        opt_u = torch.optim.SGD(mu.parameters(), lr=0.01, momentum=0.9)
        y_src = torch.full((len(X),), source, device=dev)
        for _ in range(self.unlearn_steps):
            opt_u.zero_grad(set_to_none=True)
            F.cross_entropy(mu(self(X)), y_src).backward()
            opt_u.step()
        mu.eval().requires_grad_(False)
        logit = self.logit.to(dev).clone().requires_grad_(True)
        opt = torch.optim.Adam([logit], lr=self.lr)
        y_t = torch.full((len(X),), target, device=dev)
        for _ in range(self.steps):
            Xs = apply_sticker(X, torch.sigmoid(logit))
            loss = F.cross_entropy(m(Xs), y_t) + F.cross_entropy(mu(Xs), y_t)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        self.logit = logit.detach().cpu()
