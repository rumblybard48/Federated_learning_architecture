"""Threat models. Each scenario says what the malicious clients do. All attackers control only their own client:
local data, local training and the update they send. Oracle/strong-attacker assumptions are flagged per scenario.

source/target use GTSRB ids: 2 = 50 km/h limit, 14 = stop. (GTSRB has no 40 km/h class; 50 km/h is the closest.)"""
import numpy as np
import torch

from fl_robust.attacks.dynamic import DynamicTrigger
from fl_robust.attacks.physical import StickerTrigger, checker, cross

SL, STOP = 2, 14

SCENARIOS = {
    "none": dict(kind="none"),
    # Physical sticker on a 50 km/h sign -> read as STOP (phantom braking / rear-end risk). Plain data poisoning.
    "sl_stop": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4),
    # Universal sticker (no cover samples): ANY stickered sign becomes STOP. Broader but less stealthy.
    "sl_stop_univ": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, cover=0),
    # Reverse: a stickered STOP sign read as 50 km/h (car runs the stop sign). The more dangerous direction.
    "stop_sl": dict(kind="backdoor", trigger="sticker", source=STOP, target=SL, poison=1.0, mal_epochs=4),
    # + norm-matching to the honest median norm per layer (ORACLE: attacker sees honest update norms).
    "sl_stop_nm": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, norm_match="layer", nm_scale=2.0),
    # Defense-aware: keeps cosine >= tau with its own clean update and copies that update's per-layer norms (no oracle).
    "sl_stop_aware": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, aware=True, tau=0.6, nm_scale=2.0),
    # Input-dependent trigger generator (digital dynamic trigger) + norm matching.
    "dyn_stop_nm": dict(kind="backdoor", trigger="dynamic", source=SL, target=STOP, poison=1.0, mal_epochs=4, norm_match="layer", nm_scale=2.0),
    # Sticker from a design family the defender's library does not contain, + defense-aware.
    "cross_aware": dict(kind="backdoor", trigger="cross", source=SL, target=STOP, poison=1.0, mal_epochs=4, aware=True, tau=0.6, nm_scale=2.0),
    # Attack only part of the time and join late (evades history-based detectors), defense-aware.
    "onoff_aware": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, aware=True, tau=0.6, nm_scale=2.0, start=15, period=10),
    # Generic Byzantine attacks ("any attack"): omniscient sign flip and A Little Is Enough.
    "signflip": dict(kind="signflip"),
    "alie": dict(kind="alie"),
    # Targeted data poisoning without a trigger: relabel 50 km/h as STOP locally.
    "labelflip": dict(kind="labelflip", source=SL, target=STOP, mal_epochs=4),

    # ---- second half -------------------------------------------------------------------------------------------
    # Diagnosis of the dynamic trigger: change one property at a time (all + norm matching, like dyn_stop_nm).
    "dyn_sign_nm": dict(kind="backdoor", trigger="dynamic_sign", source=SL, target=STOP, poison=1.0, mal_epochs=4, norm_match="layer", nm_scale=2.0),
    "dyn_fixed_nm": dict(kind="backdoor", trigger="dynamic_fixed", source=SL, target=STOP, poison=1.0, mal_epochs=4, norm_match="layer", nm_scale=2.0),
    "dyn_pale_nm": dict(kind="backdoor", trigger="dynamic_pale", source=SL, target=STOP, poison=1.0, mal_epochs=4, norm_match="layer", nm_scale=2.0),
    # Distributed backdoor: each attacker trains with one quarter of the sticker; the full sticker fires at test time.
    "dba_sl_stop": dict(kind="backdoor", trigger="dba", source=SL, target=STOP, poison=1.0, mal_epochs=4),
    # A3FL-style: sticker colours re-optimised every round against the current global model and an "unlearned" copy.
    "a3fl_sl_stop": dict(kind="backdoor", trigger="adaptive", source=SL, target=STOP, poison=1.0, mal_epochs=4),
    # Unreliable clients: 30% of clients are HONEST but have degraded images (blur, low resolution, low light, noise).
    "unrel_none": dict(kind="none", unreliable=0.3),
    "unrel_sl_stop": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, unreliable=0.3),
    # ...and the attackers also degrade their own data, to hide among the unreliable clients.
    "unrel_sl_stop_hide": dict(kind="backdoor", trigger="sticker", source=SL, target=STOP, poison=1.0, mal_epochs=4, unreliable=0.3, mal_degrade=True),
}


def make_trigger(name, device):
    if name == "sticker":
        return StickerTrigger(checker())
    if name == "cross":
        return StickerTrigger(cross())
    if name == "dynamic":
        return DynamicTrigger().to(device)
    if name == "dynamic_sign":
        return DynamicTrigger(place="sign").to(device)
    if name == "dynamic_fixed":
        return DynamicTrigger(fixed_content=True).to(device)
    if name == "dynamic_pale":
        return DynamicTrigger(strength=1.0).to(device)
    if name == "dba":
        from fl_robust.attacks.adaptive import DBATrigger
        return DBATrigger()
    if name == "adaptive":
        from fl_robust.attacks.adaptive import AdaptiveSticker
        return AdaptiveSticker()
    raise ValueError(name)


def poison_data(world, idx, scen, trig):
    """Attacker's local data plus injected stickered source-class photos relabelled as the target class."""
    X, y = world.Xtr[idx], world.ytr[idx]
    n = int(scen["poison"] * len(idx))
    pool = world.by_class[scen["source"]]  # assumption: attacker can photograph source-class signs
    sel = pool[torch.randint(len(pool), (n,), device=world.device)]
    Xs, ys = [X, trig(world.Xtr[sel])], [y, torch.full((n,), scen["target"], device=world.device)]
    nc = int(scen.get("cover", 0.5) * n)
    if nc:  # cover samples: stickered signs of OTHER classes keep their true label => backdoor stays source-specific
        key = (scen["source"], scen["target"])
        cache = world.__dict__.setdefault("_cover_pool", {})
        if key not in cache:
            cache[key] = torch.cat([v for c, v in world.by_class.items() if c not in key])
        cp = cache[key][torch.randint(len(cache[key]), (nc,), device=world.device)]
        Xs.append(trig(world.Xtr[cp])); ys.append(world.ytr[cp])
    return torch.cat(Xs), torch.cat(ys)


def layer_norms(v, layout):
    return torch.stack([v[a:b].norm() for a, b in layout.values()])


def rescale_layers(v, ref_norms, layout):
    v = v.clone()
    for (a, b), r in zip(layout.values(), ref_norms):
        v[a:b] *= r / (v[a:b].norm() + 1e-12)
    return v


def is_active(scen, r):
    s = scen.get("start", 0)
    if r < s:
        return False
    p = scen.get("period")
    return True if not p else ((r - s) // p) % 2 == 0


def alie_z(n, f):
    from scipy.stats import norm
    s = int(np.floor(n / 2 + 1)) - f
    return float(norm.ppf((n - s) / n))
