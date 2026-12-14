"""Physically-plausible sticker triggers.
A sticker is a small k x k colour grid stuck on the sign. Every application draws a fresh pose: size, position on the
sign, 90-degree rotation / mirror, sticker brightness, sensor noise, and a global lighting gain. So the trigger is
dynamic (never the same pixels twice) and has to survive the kind of variation a camera on a moving car sees.
(Simulation caveat: stickers are composited digitally onto 32x32 GTSRB crops, not photographed on real signs.)"""
import torch
import torch.nn.functional as F

PALETTE = torch.tensor([[1, 1, 0], [0, 0, 0], [1, 0, 0], [1, 1, 1], [0, 0, 1], [1, .5, 0], [0, 1, 0], [1, 0, 1]], dtype=torch.float32)


def checker(c1=(1, 1, 0), c2=(0, 0, 0)):
    """2x2 checkerboard (default yellow/black): the attacker's 'seen' sticker."""
    a, b = torch.tensor(c1, dtype=torch.float32), torch.tensor(c2, dtype=torch.float32)
    return torch.stack([torch.stack([a, b]), torch.stack([b, a])])


def cross(fg=(1, 0, 1), bg=(1, 1, 1)):
    """3x3 plus-shaped sticker (magenta on white): a design from a different family than the defender's library."""
    f, b = torch.tensor(fg, dtype=torch.float32), torch.tensor(bg, dtype=torch.float32)
    g = torch.stack([b] * 9).view(3, 3, 3).clone()
    g[1, :], g[:, 1] = f, f
    return g


def random_grids(n, k, gen=None, device="cpu"):
    """n random k x k grids with each cell drawn from the palette (the defender's generic sticker family)."""
    idx = torch.randint(0, len(PALETTE), (n, k, k), generator=gen)
    return PALETTE[idx].to(device)


def apply_sticker(X, design, sizes=(4, 5, 6, 7), margin=4, lighting=(0.75, 1.25), noise=0.02):
    """Stick `design` ((K,K,3) shared, or (N,K,K,3) per image) on each image of X (N,3,H,W) with a fresh random pose."""
    N, _, H, W = X.shape
    dev = X.device
    out = X.clone()
    nhwc = out.permute(0, 2, 3, 1)  # view of `out`
    size = torch.tensor(sizes, device=dev)[torch.randint(0, len(sizes), (N,), device=dev)]
    for s in sizes:
        idx = (size == s).nonzero().squeeze(1)
        n = len(idx)
        if n == 0:
            continue
        d = design.to(dev)
        d = d[idx] if d.dim() == 4 else d[None].expand(n, -1, -1, -1)
        patch = F.interpolate(d.permute(0, 3, 1, 2), size=(s, s), mode="nearest").permute(0, 2, 3, 1)
        patch = torch.where((torch.rand(n, device=dev) < .5)[:, None, None, None], patch.flip(2), patch)
        patch = torch.where((torch.rand(n, device=dev) < .5)[:, None, None, None], patch.transpose(1, 2), patch)
        gain = 0.8 + 0.4 * torch.rand(n, 1, 1, 1, device=dev)
        patch = (patch * gain + noise * torch.randn_like(patch)).clamp(0, 1)
        y0 = torch.randint(margin, H - s - margin + 1, (n,), device=dev)
        x0 = torch.randint(margin, W - s - margin + 1, (n,), device=dev)
        ar = torch.arange(s, device=dev)
        loc = (idx[:, None, None], (y0[:, None] + ar)[:, :, None], (x0[:, None] + ar)[:, None, :])
        if d.isnan().any():  # NaN cells are transparent (used by the DBA trigger pieces)
            patch = torch.where(patch.isnan(), nhwc[loc], patch)
        nhwc[loc] = patch
    if lighting:
        out = out * (lighting[0] + (lighting[1] - lighting[0]) * torch.rand(N, 1, 1, 1, device=dev))
    return out.clamp(0, 1)


class StickerTrigger:
    """Callable trigger: X -> X with the sticker pose re-drawn on every call."""

    def __init__(self, design, **kw):
        self.design, self.kw = design, kw

    def __call__(self, X):
        return apply_sticker(X, self.design, **self.kw)
