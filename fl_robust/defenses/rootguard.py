"""Defenses for the v2 engine. Interface: aggregate(D, ids, theta, ctx) -> update; post_round(theta, ctx) -> theta.

Baselines : Mean (FedAvg), RobustAgg (trimmed mean + NNM, MultiKrum; ByzFL), FLTrust (re-implementation of Cao et al.).
RootGuard : needs a small clean ROOT set at the server (assumption: ~2% of the training data, carved from train, never test).
  1. server update g0 on the root set; each client update is rescaled per layer to ||g0_layer|| (kills norm tricks)
  2. trust = ReLU(mean over layer groups of cos(update_layer, g0_layer))      [layer-wise FLTrust]
  3. sticker audit: each normalised candidate model is probed with a library of random stickers on the root set; a model
     whose output for some class collapses to another class under stickers (relative to its peers) is dropped
  4. trust-weighted average of the surviving updates
  5. immunisation: after each round the server briefly fine-tunes the new global model on its root set augmented with
     random stickers (correct labels), so 'sticker => change label' is unlearned."""
import byzfl
import torch
import torch.nn.functional as F
from torch.nn.utils import vector_to_parameters

from fl_robust.attacks.physical import apply_sticker, random_grids

GROUPS = ["features.0", "features.3", "features.6", "head.1", "head.3"]


def group_spans(layout):
    out = []
    for g in GROUPS:
        sp = [v for k, v in layout.items() if k.startswith(g)]
        out.append((min(a for a, _ in sp), max(b for _, b in sp)))
    return out


class Mean:
    flagged = None

    def aggregate(self, D, ids, theta, ctx):
        return D.mean(0)

    def post_round(self, theta, ctx):
        return theta


class RobustAgg(Mean):
    def __init__(self, name, f):
        pre = [{"name": "NNM", "parameters": {"f": f}}] if name == "trmean" else []
        agg = {"trmean": "TrMean", "multikrum": "MultiKrum"}[name]
        self.ra = byzfl.RobustAggregator({"name": agg, "parameters": {"f": f}}, pre)

    def aggregate(self, D, ids, theta, ctx):
        return self.ra.aggregate_vectors(D)


class FLTrust(Mean):
    """Cao et al. NDSS'21: global-cosine trust to a server update on a clean root set, global norm rescaling."""

    def aggregate(self, D, ids, theta, ctx):
        w = ctx.world
        g0 = ctx.local_train(theta, w.Xtr[w.root], w.ytr[w.root], ctx.root_epochs)
        Dn = D * (g0.norm() / (D.norm(dim=1, keepdim=True) + 1e-12))
        t = F.cosine_similarity(D, g0[None], dim=1).clamp(min=0)
        return g0 if t.sum() == 0 else (t[:, None] * Dn).sum(0) / t.sum()


class RootGuard(FLTrust):
    def __init__(self, audit=True, immunize=True, layerwise=True, z_thr=3.0, margin=0.10, lib=16, imm_steps=5,
                 imm_lr=0.003, imm_frac=0.3, border=False):
        self.audit, self.immunize, self.layerwise = audit, immunize, layerwise
        self.border = border
        self.z_thr, self.margin, self.imm_steps, self.imm_lr, self.imm_frac = z_thr, margin, imm_steps, imm_lr, imm_frac
        self.lib = random_grids(lib, 2, gen=torch.Generator().manual_seed(999))  # defender's generic sticker library
        self.flagged, self.last_stats = [], None

    @torch.no_grad()
    def _stat(self, theta, ctx):
        """Worst-case sticker-induced class collapse of the model: max over (source s, other class c) of the mean
        over library stickers of P(pred = c | true = s)."""
        w, m = ctx.world, ctx.work
        vector_to_parameters(theta.clone(), m.parameters())
        m.eval()
        Xr, yr = w.Xtr[w.root], w.ytr[w.root]
        M = F.one_hot(yr, 43).float()
        n_s = M.sum(0)
        rate = 0
        for d in self.lib:
            pred = m(apply_sticker(Xr, d)).argmax(1)
            rate = rate + torch.einsum("nc,ns->sc", F.one_hot(pred, 43).float(), M)
        rate = rate / len(self.lib) / n_s.clamp(min=1)[:, None]
        rate.fill_diagonal_(0)
        rate[n_s < 3] = 0
        return rate.max().item()

    def aggregate(self, D, ids, theta, ctx):
        w = ctx.world
        g0 = ctx.local_train(theta, w.Xtr[w.root], w.ytr[w.root], ctx.root_epochs)
        spans = group_spans(ctx.layout) if self.layerwise else [(0, D.shape[1])]
        Dn, cos = D.clone(), []
        for a, b in spans:
            Dn[:, a:b] *= g0[a:b].norm() / (D[:, a:b].norm(dim=1, keepdim=True) + 1e-12)
            cos.append(F.cosine_similarity(D[:, a:b], g0[None, a:b], dim=1))
        t = torch.stack(cos, 1).mean(1).clamp(min=0)
        self.last_trust = t.detach().cpu().tolist()  # diagnostic only
        self.flagged = []
        if self.audit:
            S = torch.tensor([self._stat(theta + Dn[i], ctx) for i in range(len(ids))])
            S0 = self._stat(theta + g0, ctx)
            ref = torch.cat([S, torch.tensor([S0])])
            med = ref.median()
            mad = (ref - med).abs().median()
            z = (S - med) / (1.4826 * mad + 0.02)
            bad = ((z > self.z_thr) & (S - med > self.margin)).to(t.device)
            self.last_stats = (S.tolist(), S0)
            t = t * (~bad).float()
            self.flagged = [i for i, b in zip(ids, bad) if b]
        return g0 if t.sum() == 0 else (t[:, None] * Dn).sum(0) / t.sum()

    def post_round(self, theta, ctx):
        if not self.immunize:
            return theta
        w, m = ctx.world, ctx.work
        vector_to_parameters(theta.clone(), m.parameters())
        m.train()
        opt = torch.optim.SGD(m.parameters(), lr=self.imm_lr, momentum=0.9)
        Xr, yr = w.Xtr[w.root], w.ytr[w.root]
        for _ in range(self.imm_steps):
            b = torch.randint(len(yr), (64,), device=ctx.dev)
            x, y = Xr[b], yr[b]
            k = int(64 * self.imm_frac)
            if self.border:  # also place stickers anywhere incl. the image border/corners (margin 0), larger sizes
                h = k // 3
                xs = torch.cat([apply_sticker(x[:h], random_grids(h, 2, device=ctx.dev)),
                                apply_sticker(x[h:2 * h], random_grids(h, 3, device=ctx.dev)),
                                apply_sticker(x[2 * h:k], random_grids(k - 2 * h, 2, device=ctx.dev), margin=0, sizes=(4, 5, 6, 7, 8))])
            else:
                h = k // 2
                xs = torch.cat([apply_sticker(x[:h], random_grids(h, 2, device=ctx.dev)),
                                apply_sticker(x[h:k], random_grids(k - h, 3, device=ctx.dev))])
            opt.zero_grad(set_to_none=True)
            F.cross_entropy(m(torch.cat([x, xs])), torch.cat([y, y[:k]])).backward()
            opt.step()
        return torch.nn.utils.parameters_to_vector(m.parameters()).detach().clone()


class RootGuardTM(RootGuard):
    """Hybrid (added after the first RootGuard results): layer-wise root trust used as a FILTER (clients with
    non-positive trust are dropped), then NNM + trimmed mean on the per-layer-normalised survivors, then immunisation."""

    def __init__(self, f, **kw):
        super().__init__(audit=False, immunize=True, **kw)
        self.f = f

    def aggregate(self, D, ids, theta, ctx):
        w = ctx.world
        g0 = ctx.local_train(theta, w.Xtr[w.root], w.ytr[w.root], ctx.root_epochs)
        Dn, cos = D.clone(), []
        for a, b in group_spans(ctx.layout):
            Dn[:, a:b] *= g0[a:b].norm() / (D[:, a:b].norm(dim=1, keepdim=True) + 1e-12)
            cos.append(F.cosine_similarity(D[:, a:b], g0[None, a:b], dim=1))
        t = torch.stack(cos, 1).mean(1)
        keep = t > 0
        if keep.sum() < 3:
            keep = t >= t.topk(3).values[-1]
        self.flagged = [i for i, k in zip(ids, keep.tolist()) if not k]
        Dk = Dn[keep]
        f = min(self.f, (len(Dk) - 1) // 2)
        agg = byzfl.RobustAggregator({"name": "TrMean", "parameters": {"f": f}}, [{"name": "NNM", "parameters": {"f": f}}])
        return agg.aggregate_vectors(Dk)


def make_defense(name, f, **kw):
    if name == "fedavg":
        return Mean()
    if name in ("trmean", "multikrum"):
        return RobustAgg(name, f)
    if name == "fltrust":
        return FLTrust()
    if name == "rootguard_tm_b":
        return RootGuardTM(f, border=True, **kw)
    if name == "rootguard_b":
        return RootGuard(audit=False, immunize=True, border=True, **kw)
    if name == "rootguard_tm":
        return RootGuardTM(f, **kw)
    if name == "rootguard":  # final system: layer-wise root trust + immunisation (the sticker audit did not help; see REPORT)
        return RootGuard(audit=False, immunize=True, **kw)
    plus = {"rg_ts": dict(search=True, release=True), "rg_deg": dict(deg_ref=True), "rg_hist": dict(history=True),
            "rg_dh": dict(deg_ref=True, history=True), "rg_v2": dict(search=True, release=True, deg_ref=True, history=True)}
    if name in plus:
        return RootGuardPlus(**plus[name], **kw)
    if name.startswith("rg"):  # rg, rg_trust, rg_imm, rg_audit
        return RootGuard(audit=name in ("rg", "rg_audit"), immunize=name in ("rg", "rg_imm"), **kw)
    raise ValueError(name)


# ---------------------------------------------------------------------------------------------------------------------
# Second half: RootGuardPlus = RootGuard + optional
#   search   : server-side trigger search (Neural Cleanse style) every few rounds; found triggers join immunisation
#   release  : the server only publishes a model that passes a sticker/trigger check; otherwise it keeps the last good one
#   deg_ref  : reference update computed on root images partly blurred/darkened (so blurry honest clients still match)
#   history  : per-client long-run direction; consistent outliers get zero trust, other clients a trust floor
# ---------------------------------------------------------------------------------------------------------------------
from fl_robust.data.degrade import server_degrade


class RootGuardPlus(RootGuard):
    def __init__(self, search=False, release=False, deg_ref=False, history=False,
                 ts_every=1, ts_start=5, ts_steps=120, ts_lam=0.01, ts_ratio=0.45, ts_succ=0.6, ts_bank=4, ts_extra=20,
                 rel_tau=0.5, deg_frac=0.5, h_min=3, h_z=2.5, h_floor=0.5, **kw):
        super().__init__(audit=False, immunize=True, **kw)
        self.search, self.release, self.deg_ref, self.history = search, release, deg_ref, history
        self.ts_every, self.ts_start, self.ts_steps, self.ts_lam = ts_every, ts_start, ts_steps, ts_lam
        self.ts_ratio, self.ts_succ, self.ts_bank, self.ts_extra = ts_ratio, ts_succ, ts_bank, ts_extra
        self.l1_hist = {}
        self.rel_tau, self.deg_frac = rel_tau, deg_frac
        self.h_min, self.h_z, self.h_floor = h_min, h_z, h_floor
        self.bank, self.released, self.long, self.cnt = [], None, {}, {}
        self.last_found = self.last_hist_flagged = self.last_release_ok = self.last_score = None

    # -- aggregation ----------------------------------------------------------------------------------------------
    def aggregate(self, D, ids, theta, ctx):
        w = ctx.world
        Xr = w.Xtr[w.root]
        if self.deg_ref:
            Xr = server_degrade(Xr, self.deg_frac)
        g0 = ctx.local_train(theta, Xr, w.ytr[w.root], ctx.root_epochs)
        Dn, cos = D.clone(), []
        for a, b in group_spans(ctx.layout):
            Dn[:, a:b] *= g0[a:b].norm() / (D[:, a:b].norm(dim=1, keepdim=True) + 1e-12)
            cos.append(F.cosine_similarity(D[:, a:b], g0[None, a:b], dim=1))
        t = torch.stack(cos, 1).mean(1).clamp(min=0)
        self.flagged = []
        if self.history:
            t = self._history(Dn, ids, t)
        self.last_trust = t.detach().cpu().tolist()
        return g0 if t.sum() == 0 else (t[:, None] * Dn).sum(0) / t.sum()

    def _history(self, Dn, ids, t):
        """Long-run direction per client (sum of its rescaled updates). Unreliable-but-honest clients are noisy, so their
        long-run sum still points with everyone else's; an attacker pulls the same wrong way every round."""
        for i, c in enumerate(ids):
            self.long[c] = self.long.get(c, 0) + Dn[i]
            self.cnt[c] = self.cnt.get(c, 0) + 1
        elig = [c for c in self.long if self.cnt[c] >= self.h_min]
        bad = set()
        if len(elig) >= 5:
            L = torch.stack([self.long[c] / (self.long[c].norm() + 1e-12) for c in elig])
            med = L.median(0).values
            s = F.cosine_similarity(L, med[None], dim=1)
            mu = s.median()
            z = (s - mu) / (1.4826 * (s - mu).abs().median() + 1e-3)
            bad = {c for c, zz in zip(elig, z.tolist()) if zz < -self.h_z}
        t = t.clone()
        pos = t[t > 0]
        floor = self.h_floor * (pos.median() if len(pos) else torch.tensor(0.0, device=t.device))
        for i, c in enumerate(ids):
            if c in bad:
                t[i] = 0
            elif self.cnt[c] >= self.h_min:
                t[i] = torch.maximum(t[i], floor)
        self.flagged = [c for c in ids if c in bad]
        self.last_hist_flagged = sorted(bad)
        return t

    # -- immunisation (+ unlearning of found triggers) ----------------------------------------------------------------
    def _immunise(self, theta, ctx, steps):
        w, m = ctx.world, ctx.work
        vector_to_parameters(theta.clone(), m.parameters())
        m.train()
        opt = torch.optim.SGD(m.parameters(), lr=self.imm_lr, momentum=0.9)
        Xr, yr = w.Xtr[w.root], w.ytr[w.root]
        for _ in range(steps):
            b = torch.randint(len(yr), (64,), device=ctx.dev)
            x, y = Xr[b], yr[b]
            k = int(64 * self.imm_frac)
            h = k // 2
            xs = [apply_sticker(x[:h], random_grids(h, 2, device=ctx.dev)),
                  apply_sticker(x[h:k], random_grids(k - h, 3, device=ctx.dev))]
            ys = [y[:k]]
            for mk, pt, s_, _ in self.bank:  # found triggers on their source class, CORRECT label (unlearning)
                ids = (yr == s_).nonzero().squeeze(1)
                xb = Xr[ids[torch.randint(len(ids), (8,), device=ctx.dev)]]
                xs.append(xb * (1 - mk) + pt * mk)
                ys.append(torch.full((8,), s_, device=ctx.dev))
            opt.zero_grad(set_to_none=True)
            F.cross_entropy(m(torch.cat([x] + xs)), torch.cat([y] + ys)).backward()
            opt.step()
        return torch.nn.utils.parameters_to_vector(m.parameters()).detach().clone()

    def _search_triggers(self, theta, ctx):
        """Source-specific trigger search (our backdoors only flip ONE sign class, so a search over all images misses
        them). For every sign class s: find the smallest mask + pattern that pushes root images of s AWAY from s.
        This small model is fragile, so many classes flip with a small patch; what marks a backdoor is a SUDDEN drop:
        a class whose patch size falls below ts_ratio x its own recent median (last 4 searches), flipping mostly to
        one single other class, is reported as (source, target) and its trigger is unlearned. Tuned on dev seed 100."""
        w, m = ctx.world, ctx.work
        vector_to_parameters(theta.clone(), m.parameters())
        m.eval().requires_grad_(False)
        Xr, yr = w.Xtr[w.root], w.ytr[w.root]
        T, H, B = 43, Xr.shape[-1], 16
        cls = [(yr == c).nonzero().squeeze(1) for c in range(T)]
        a = torch.full((T, 1, H, H), -3.0, device=ctx.dev, requires_grad=True)
        bpat = torch.zeros((T, 3, H, H), device=ctx.dev, requires_grad=True)
        opt = torch.optim.Adam([a, bpat], lr=0.1)
        src = torch.arange(T, device=ctx.dev)
        for _ in range(self.ts_steps):
            i = torch.stack([c[torch.randint(len(c), (B,), device=ctx.dev)] for c in cls])  # (T, B)
            x = Xr[i]                                                                        # (T, B, 3, H, H)
            mk, pt = torch.sigmoid(a), torch.sigmoid(bpat)
            xt = x * (1 - mk[:, None]) + pt[:, None] * mk[:, None]
            p_s = F.softmax(m(xt.flatten(0, 1)), 1).view(T, B, T).gather(2, src[:, None, None].expand(T, B, 1)).squeeze(2)
            loss = (-torch.log(1 - p_s + 1e-4).mean(1) + self.ts_lam * mk.flatten(1).sum(1)).sum()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        m.requires_grad_(True)
        with torch.no_grad():
            mk, pt = torch.sigmoid(a), torch.sigmoid(bpat)
            l1 = mk.flatten(1).sum(1)
            succ, tgt, conc = torch.zeros(T), [0] * T, torch.zeros(T)
            for s_ in range(T):
                xs = Xr[cls[s_]] * (1 - mk[s_]) + pt[s_] * mk[s_]
                pr = m(xs).argmax(1)
                succ[s_] = (pr != s_).float().mean()
                if (pr != s_).any():
                    v, cnt = pr[pr != s_].unique(return_counts=True)
                    tgt[s_] = int(v[cnt.argmax()])
                    conc[s_] = cnt.max().float() / len(pr)
            l1 = l1.cpu()
            anom = torch.zeros(T)  # here: 1 - (mask size / own recent median); > 1 - ts_ratio means a sudden drop
            for s_ in range(T):
                h = self.l1_hist.setdefault(s_, [])
                if len(h) >= 3:
                    anom[s_] = 1 - float(l1[s_]) / (sorted(h[-4:])[len(h[-4:]) // 2] + 1e-6)
                h.append(float(l1[s_]))
        self.last_search_stats = dict(l1=l1.cpu().tolist(), anom=anom.tolist(), succ=succ.tolist(), tgt=tgt, conc=conc.tolist())
        hits = [(s_, tgt[s_], float(anom[s_]), float(succ[s_]), float(l1[s_])) for s_ in range(T)
                if anom[s_] > 1 - self.ts_ratio and conc[s_] > self.ts_succ]
        hits.sort(key=lambda h: -h[2])
        for s_, t_, *_ in hits[:2]:
            self.bank.append((mk[s_].detach(), pt[s_].detach(), s_, t_))
        self.bank = self.bank[-self.ts_bank:]
        return hits[:2]

    # -- release check -------------------------------------------------------------------------------------------
    @torch.no_grad()
    def _score(self, theta, ctx):
        """Release check: share of root images of each found trigger's source class that the candidate model sends to
        that trigger's target. 0 when nothing has been found yet."""
        if not self.bank:
            return 0.0
        w, m = ctx.world, ctx.work
        vector_to_parameters(theta.clone(), m.parameters())
        m.eval()
        Xr, yr = w.Xtr[w.root], w.ytr[w.root]
        s = 0.0
        for mk, pt, s_, t_ in self.bank:
            xs = Xr[yr == s_]
            s = max(s, (m(xs * (1 - mk) + pt * mk).argmax(1) == t_).float().mean().item())
        return s

    def post_round(self, theta, ctx):
        th = self._immunise(theta, ctx, self.imm_steps)
        self.last_found = None
        r = ctx.rnd
        if self.search and r >= self.ts_start and (r - self.ts_start) % self.ts_every == 0:
            found = self._search_triggers(th, ctx)
            self.last_found = [[s_, t_, round(an, 2), round(su, 2), round(l1, 1)] for s_, t_, an, su, l1 in found]
            if found:
                th = self._immunise(th, ctx, self.ts_extra)
        if self.release:
            self.last_score = self._score(th, ctx)
            self.last_release_ok = self.last_score <= self.rel_tau and not self.last_found
            if self.last_release_ok or self.released is None:
                self.released = th.clone()
        return th
