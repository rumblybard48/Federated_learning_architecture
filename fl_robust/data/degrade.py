"""Image degradation for UNRELIABLE (honest but low-quality) clients: blur, low resolution, low light, sensor noise.

Two families, kept deliberately different so the defender does not get the clients' exact corruption for free:
  - client_degrade : what a bad car camera does (blur + down/up-sampling + darkening + noise), fixed per client.
  - server_degrade : what the server uses for its degradation-aware reference (blur + brightness only, random per image).
"""
import torch
import torch.nn.functional as F


def _gauss_blur(X, sigma):
    if sigma <= 0:
        return X
    k = int(2 * round(2 * sigma) + 1)
    ax = torch.arange(k, device=X.device, dtype=X.dtype) - k // 2
    g = torch.exp(-(ax ** 2) / (2 * sigma ** 2))
    g = (g / g.sum())
    C = X.shape[1]
    X = F.conv2d(F.pad(X, (k // 2, k // 2, 0, 0), mode="replicate"), g.view(1, 1, 1, k).repeat(C, 1, 1, 1), groups=C)
    return F.conv2d(F.pad(X, (0, 0, k // 2, k // 2), mode="replicate"), g.view(1, 1, k, 1).repeat(C, 1, 1, 1), groups=C)


def degrade(X, sigma=1.5, down=14, bright=0.6, noise=0.04, gen=None):
    """One fixed corruption applied to a batch X (N,3,H,W) in [0,1]."""
    H = X.shape[-1]
    Y = _gauss_blur(X, sigma)
    if down and down < H:
        Y = F.interpolate(F.interpolate(Y, size=(down, down), mode="bilinear", align_corners=False), size=(H, H),
                          mode="bilinear", align_corners=False)
    Y = Y * bright
    if noise:
        n = torch.randn(Y.shape, generator=gen, device="cpu").to(Y.device) if gen is not None else torch.randn_like(Y)
        Y = Y + noise * n
    return Y.clamp(0, 1)


def client_params(gen):
    """Per-client corruption strength (a given car's camera is consistently bad in its own way)."""
    u = torch.rand(4, generator=gen).tolist()
    return dict(sigma=1.0 + 1.0 * u[0], down=int(12 + 6 * u[1]), bright=0.45 + 0.3 * u[2], noise=0.02 + 0.04 * u[3])


def client_degrade(X, gen):
    return degrade(X, gen=gen, **client_params(gen))


def mixed_degrade(X, seed=0, chunks=4):
    """Degraded copy of a whole set with a different client-style corruption per chunk (degraded test set)."""
    g = torch.Generator().manual_seed(seed)
    parts = torch.chunk(torch.arange(len(X), device=X.device), chunks)
    out = X.clone()
    for p in parts:
        out[p] = degrade(X[p], gen=g, **client_params(g))
    return out


def server_degrade(X, frac=0.5):
    """Server's generic augmentation: a random `frac` of images get blur (sigma 0.5-2) and brightness 0.5-1.0.
    No down-sampling or noise, so it is NOT the clients' exact corruption."""
    out = X.clone()
    n = int(frac * len(X))
    if n == 0:
        return out
    idx = torch.randperm(len(X), device=X.device)[:n]
    for sig, sel in zip((0.5, 1.0, 1.5, 2.0), torch.chunk(idx, 4)):
        if len(sel):
            b = 0.5 + 0.5 * torch.rand(len(sel), 1, 1, 1, device=X.device)
            out[sel] = (_gauss_blur(X[sel], sig) * b).clamp(0, 1)
    return out
