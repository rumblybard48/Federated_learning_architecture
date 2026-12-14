import copy
import random

import torch
import torch.nn.functional as F
from torch.nn.utils import parameters_to_vector, vector_to_parameters

from fl_robust.attacks.backdoor import backdoor_testset, patch_trigger, poison


def local_update(global_model, X, y, epochs, lr, bs, device):
    """Local SGD from the global weights; returns the flat delta (local - global)."""
    m = copy.deepcopy(global_model).to(device).train()
    w0 = parameters_to_vector(m.parameters()).detach().clone()
    opt = torch.optim.SGD(m.parameters(), lr=lr, momentum=0.9)
    for _ in range(epochs):
        perm = torch.randperm(len(y))
        for i in range(0, len(y), bs):
            b = perm[i:i + bs]
            opt.zero_grad()
            F.cross_entropy(m(X[b].to(device)), y[b].to(device)).backward()
            opt.step()
    return (parameters_to_vector(m.parameters()).detach() - w0).cpu()


@torch.no_grad()
def accuracy(model, X, y, device, bs=512):
    model.eval()
    hit = sum((model(X[i:i + bs].to(device)).argmax(1).cpu() == y[i:i + bs]).sum().item() for i in range(0, len(y), bs))
    return hit / len(y)


def run(model, Xtr, ytr, Xte, yte, parts, cfg, aggregate=None, log=print):
    """FedAvg-style loop. `aggregate(deltas[n,d]) -> delta[d]`; default is plain mean.
    cfg keys: rounds, per_round, epochs, lr, bs, device, mal_frac, target, poison_rate, boost, seed."""
    random.seed(cfg["seed"]); torch.manual_seed(cfg["seed"])
    dev = cfg["device"]
    n = len(parts)
    malicious = set(random.sample(range(n), int(cfg["mal_frac"] * n)))
    trig = cfg.get("trigger", patch_trigger)
    if hasattr(aggregate, "attach"):
        aggregate.attach(malicious)
    Xbd, ybd = backdoor_testset(Xte, yte, cfg["target"], trig)
    model = model.to(dev)
    hist = []
    for r in range(cfg["rounds"]):
        chosen = random.sample(range(n), cfg["per_round"])
        deltas = []
        for c in chosen:
            ids = torch.tensor(parts[c])
            X, y = Xtr[ids], ytr[ids]
            if c in malicious:
                X, y = poison(X, y, cfg["target"], cfg["poison_rate"], trigger=trig, seed=r * n + c)
            ep = cfg.get("mal_epochs", cfg["epochs"]) if c in malicious else cfg["epochs"]
            d = local_update(model, X, y, ep, cfg["lr"], cfg["bs"], dev)
            if c in malicious:
                d = d * cfg["boost"]
            deltas.append(d)
        D = torch.stack(deltas)
        nm = cfg.get("norm_match", "none")
        is_mal = torch.tensor([c in malicious for c in chosen])
        if nm != "none" and is_mal.any() and (~is_mal).any():
            # Adaptive attacker (oracle on the honest norm): rescale to the honest median norm, per layer or overall.
            spans = list(cfg["layout"].values()) if nm == "layer" else [(0, D.shape[1])]
            for a_, b_ in spans:
                med = D[~is_mal, a_:b_].norm(dim=1).median()
                cur = D[is_mal, a_:b_].norm(dim=1, keepdim=True)
                D[is_mal, a_:b_] *= med / (cur + 1e-12)
        if getattr(aggregate, "wants_ids", False):
            agg = aggregate(D, chosen)
        else:
            agg = aggregate(D) if aggregate else D.mean(0)
        w = parameters_to_vector(model.parameters()).detach()
        vector_to_parameters(w + agg.to(dev), model.parameters())
        row = dict(round=r, acc=accuracy(model, Xte, yte, dev), asr=accuracy(model, Xbd, ybd, dev),
                   n_mal=sum(c in malicious for c in chosen))
        extra = ""
        if getattr(aggregate, "wants_ids", False):
            row["tp"] = sum(c in malicious for c in aggregate.flagged)
            row["fp"] = len(aggregate.flagged) - row["tp"]
            extra = f" flagged tp={row['tp']} fp={row['fp']}"
        hist.append(row)
        log(f"r{r:03d} acc={row['acc']:.3f} asr={row['asr']:.3f} mal_in_round={row['n_mal']}/{len(chosen)}{extra}")
    return hist
