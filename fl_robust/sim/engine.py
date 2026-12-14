import random
from types import SimpleNamespace

import numpy as np
import torch
import torch.nn.functional as F
from torch.nn.utils import parameters_to_vector, vector_to_parameters

from fl_robust.attacks.physical import StickerTrigger, checker
from fl_robust.data.degrade import client_params, degrade, mixed_degrade
from fl_robust.attacks.threat import (SCENARIOS, STOP, SL, alie_z, is_active, layer_norms, make_trigger, poison_data,
                                      rescale_layers)
from fl_robust.defenses.hog import layout_from
from fl_robust.models.traffic_cnn import TrafficCNN


def local_train(ctx, theta, X, y, epochs):
    """Local SGD from `theta`; returns the update (local - theta). Reuses one work model; theta is cloned because
    vector_to_parameters aliases storage."""
    m = ctx.work
    vector_to_parameters(theta.clone(), m.parameters())
    m.train()
    opt = torch.optim.SGD(m.parameters(), lr=ctx.lr, momentum=0.9)
    n = len(y)
    for _ in range(epochs):
        perm = torch.randperm(n, device=X.device)
        for i in range(0, n, ctx.bs):
            b = perm[i:i + ctx.bs]
            opt.zero_grad(set_to_none=True)
            F.cross_entropy(m(X[b]), y[b]).backward()
            opt.step()
    return (parameters_to_vector(m.parameters()).detach() - theta)


@torch.no_grad()
def predict(model, X, bs=4096):
    model.eval()
    return torch.cat([model(X[i:i + bs]).argmax(1) for i in range(0, len(X), bs)])


def craft_attack(ctx, scen, c, theta, honest, trig):
    """Update sent by malicious client c (data-level or vector-level attack)."""
    w, kind = ctx.world, scen["kind"]
    if kind in ("signflip", "alie"):
        H = torch.stack(honest)
        if kind == "signflip":
            return -H.mean(0)
        z = alie_z(ctx.per_round, max(1, ctx.n_mal_round))
        return H.mean(0) - z * H.std(0)
    idx = w.parts[c]
    if kind == "labelflip":
        y = w.ytr[idx].clone()
        y[y == scen["source"]] = scen["target"]
        return local_train(ctx, theta, w.Xtr[idx], y, scen["mal_epochs"])
    if hasattr(trig, "local"):  # DBA: this attacker only has its own piece of the sticker
        trig = trig.local(c)
    X, y = poison_data(w, idx, scen, trig)
    if scen.get("mal_degrade"):  # attacker blurs its own data to look like an unreliable client
        X = degrade(X, **ctx.deg_params[c])
    dp = local_train(ctx, theta, X, y, scen["mal_epochs"])
    nm = scen.get("norm_match", "none")
    if scen.get("aware") or nm != "none":
        dc = local_train(ctx, theta, w.Xtr[idx], w.ytr[idx], ctx.epochs)  # attacker's clean proxy of an honest update
    if scen.get("aware"):
        gam = 0.0
        for g in np.linspace(1, 0, 21):  # largest backdoor share that keeps cos(update, clean proxy) >= tau
            d = dc + float(g) * (dp - dc)
            if F.cosine_similarity(d, dc, dim=0) >= scen["tau"]:
                gam = float(g)
                break
        d = dc + gam * (dp - dc)
        return rescale_layers(d, scen.get('nm_scale', 1.0) * layer_norms(dc, ctx.layout), ctx.layout)  # copies its own clean norms: no oracle
    if nm == "layer":  # ORACLE: honest median per-layer norm
        ref = torch.stack([layer_norms(h, ctx.layout) for h in honest]).median(0).values
        return rescale_layers(dp, scen.get('nm_scale', 1.0) * ref, ctx.layout)
    return dp


@torch.no_grad()
def evaluate(ctx, theta, source, target, trig, others):
    m = ctx.work
    vector_to_parameters(theta.clone(), m.parameters())
    w = ctx.world
    pred = predict(m, w.Xte)
    ok = pred == w.yte
    Xs = w.Xte[w.yte == source]
    return dict(acc=ok.float().mean().item(), src_acc=ok[w.yte == source].float().mean().item(),
                asr=(predict(m, trig(Xs)) == target).float().mean().item(),   # stickered source -> target
                flip=(predict(m, Xs) == target).float().mean().item(),        # source -> target with NO trigger
                coll=(predict(m, trig(others)) == target).float().mean().item())  # stickered other classes -> target


def run(world, scenario, defense, seed, rounds=60, per_round=10, epochs=2, lr=0.02, bs=64, mal_frac=0.2, log=print):
    scen = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    dev = world.device
    work = TrafficCNN(world.mean, world.std).to(dev)
    layout = layout_from(work)
    theta = parameters_to_vector(TrafficCNN(world.mean, world.std).to(dev).parameters()).detach().clone()
    ctx = SimpleNamespace(world=world, work=work, layout=layout, lr=lr, bs=bs, epochs=epochs, per_round=per_round,
                          dev=dev, local_train=None, n_mal_round=0, rnd=0, deg_params={})
    ctx.local_train = lambda th, X, y, ep: local_train(ctx, th, X, y, ep)
    # server does as many SGD steps on its (smaller) root set as a median client does on its own data
    ctx.root_epochs = max(epochs, int(round(epochs * np.median([len(p_) for p_ in world.parts]) / len(world.root))))
    n = len(world.parts)
    malicious = set(random.sample(range(n), int(mal_frac * n))) if scen["kind"] != "none" else set()
    # unreliable = HONEST clients whose camera data is degraded (fixed corruption per client)
    unreliable = set()
    if scen.get("unreliable"):
        pool = [c for c in range(n) if c not in malicious]
        unreliable = set(random.Random(seed + 77).sample(pool, int(scen["unreliable"] * n)))
    gdeg = torch.Generator().manual_seed(seed + 99)
    for c in range(n):
        ctx.deg_params[c] = client_params(gdeg)
    Xloc = {c: (degrade(world.Xtr[world.parts[c]], **ctx.deg_params[c]) if c in unreliable else world.Xtr[world.parts[c]])
            for c in range(n)}
    Xte_deg = mixed_degrade(world.Xte, seed=1) if unreliable else None
    ctx.unreliable = unreliable
    source, target = scen.get("source", SL), scen.get("target", STOP)
    trig = make_trigger(scen.get("trigger", "sticker"), dev)
    eval_trig = trig if scen["kind"] == "backdoor" else StickerTrigger(checker())
    g = torch.Generator().manual_seed(7)
    oth = ((world.yte != source) & (world.yte != target)).nonzero().squeeze(1).cpu()
    others = world.Xte[oth[torch.randperm(len(oth), generator=g)[:3000]].to(dev)]
    hist = []
    for r in range(rounds):
        ctx.rnd = r
        chosen = random.sample(range(n), per_round)
        active = is_active(scen, r)
        bad = [c for c in chosen if c in malicious and active]
        ctx.n_mal_round = len(bad)
        honest = {c: local_train(ctx, theta, Xloc[c], world.ytr[world.parts[c]], epochs)
                  for c in chosen if c not in bad}
        if bad and hasattr(trig, "adapt"):  # A3FL-style: colluding attackers re-optimise the sticker this round
            trig.adapt(ctx, theta, source, target)
        H = list(honest.values())
        upd = {c: (craft_attack(ctx, scen, c, theta, H, trig) if c in bad else honest[c]) for c in chosen}
        D = torch.stack([upd[c] for c in chosen])
        agg = defense.aggregate(D, chosen, theta, ctx)
        tr = getattr(defense, 'last_trust', None)
        theta = defense.post_round(theta + agg, ctx)
        row = dict(round=r, n_mal=len(bad), **evaluate(ctx, theta, source, target, eval_trig, others))
        if Xte_deg is not None:
            vector_to_parameters(theta.clone(), work.parameters())
            row["acc_deg"] = (predict(work, Xte_deg) == world.yte).float().mean().item()
        rel = getattr(defense, "released", None)
        if rel is not None:  # the model the server would actually publish this round (release check)
            e = evaluate(ctx, rel, source, target, eval_trig, others)
            row["rel_asr"], row["rel_acc"] = e["asr"], e["acc"]
            row["rel_ok"] = getattr(defense, "last_release_ok", None)
            row["rel_score"] = getattr(defense, "last_score", None)
        for k_ in ("found", "hist_flagged"):
            if getattr(defense, "last_" + k_, None) is not None:
                row[k_] = getattr(defense, "last_" + k_)
        if tr is not None:  # diagnostic: trust given to attackers vs honest clients this round
            tm = [t for c, t in zip(chosen, tr) if c in bad]
            th = [t for c, t in zip(chosen, tr) if c not in bad]
            row["t_mal"] = sum(tm) / len(tm) if tm else None
            row["t_hon"] = sum(th) / len(th) if th else None
            row["z_mal"] = sum(t == 0 for t in tm) / len(tm) if tm else None
            row["z_hon"] = sum(t == 0 for t in th) / len(th) if th else None
            if unreliable:
                tu = [t for c, t in zip(chosen, tr) if c in unreliable and c not in bad]
                tc = [t for c, t in zip(chosen, tr) if c not in unreliable and c not in bad]
                row["t_unrel"] = sum(tu) / len(tu) if tu else None
                row["t_clean"] = sum(tc) / len(tc) if tc else None
        fl = getattr(defense, "flagged", None)
        if fl is not None:
            row["tp"] = sum(c in bad for c in fl)
            row["fp"] = len(fl) - row["tp"]
        hist.append(row)
        if r % 10 == 9 or r == rounds - 1:
            log(f"r{r:03d} acc={row['acc']:.3f} src={row['src_acc']:.3f} asr={row['asr']:.3f} flip={row['flip']:.3f} coll={row['coll']:.3f} mal={row['n_mal']}")
    return hist
