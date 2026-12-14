import torch


def patch_trigger(x, size=4, value=1.0):
    """Fixed BadNets-style square in the bottom-right corner (attack A1)."""
    x = x.clone()
    x[:, :, -size:, -size:] = value
    return x


def poison(X, y, target, rate, trigger=patch_trigger, seed=0):
    """Stamp `rate` of the non-target samples with the trigger and relabel them to `target`.
    Poisoned samples are added alongside the clean ones, so the attacker keeps main-task accuracy."""
    g = torch.Generator().manual_seed(seed)
    cand = (y != target).nonzero().squeeze(1)
    k = max(1, int(rate * len(y)))
    pick = cand[torch.randperm(len(cand), generator=g)[:k]]
    xp = trigger(X[pick])
    yp = torch.full((len(pick),), target, dtype=y.dtype)
    return torch.cat([X, xp]), torch.cat([y, yp])


def backdoor_testset(X, y, target, trigger=patch_trigger):
    """Triggered test images from non-target classes; ASR = fraction classified as `target`."""
    keep = y != target
    return trigger(X[keep]), torch.full((int(keep.sum()),), target, dtype=y.dtype)
