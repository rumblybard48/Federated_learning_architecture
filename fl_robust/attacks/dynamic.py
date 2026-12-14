import torch
import torch.nn as nn
import torch.nn.functional as F


class DynamicTrigger(nn.Module):
    """Input-conditioned trigger (attack A3). A small generator, fixed by a seed shared across attackers,
    maps each image to its own patch content (3 x size x size) and its own corner (1 of 4).
    No two poisoned inputs carry the same pixels, so defenses that look for one trigger have nothing to reconstruct.
    The generator is frozen: independently trained per-attacker generators would diverge and the
    global model could not learn a single consistent backdoor."""

    def __init__(self, seed=1234, size=6, strength=3.0, place="corner", fixed_content=False):
        """Diagnostic variants (second-half study of why this trigger beats RootGuard):
        place='sign'        -> per-image content, but placed at a random position ON the sign (same region as stickers)
        fixed_content=True  -> one fixed patch content for every image, still in the image's own corner
        strength            -> lower values give paler, less saturated patches"""
        super().__init__()
        g = torch.Generator().manual_seed(seed)
        self.size, self.strength, self.place, self.fixed_content = size, strength, place, fixed_content
        self.conv = nn.Conv2d(3, 8, 3, stride=2, padding=1)
        self.to_pat = nn.Conv2d(8, 3, 1)
        self.to_pos = nn.Conv2d(8, 1, 1)
        for p in self.parameters():
            p.data = torch.randn(p.shape, generator=g) * 0.5
        self.register_buffer("fixed_pat", torch.sigmoid(self.strength * torch.randn(1, 3, size, size, generator=g)))
        self.requires_grad_(False)

    @torch.no_grad()
    def forward(self, x):
        h = F.relu(self.conv(x))
        pat = self.to_pat(F.adaptive_avg_pool2d(h, self.size))
        pat = (pat - pat.mean((1, 2, 3), keepdim=True)) / (pat.std((1, 2, 3), keepdim=True) + 1e-6)
        pat = torch.sigmoid(self.strength * pat)
        if self.fixed_content:
            pat = self.fixed_pat.expand(len(x), -1, -1, -1)
        out, s = x.clone(), self.size
        if self.place == "sign":  # random position inside the sticker region (margin 4), redrawn every call
            H, W = x.shape[-2:]
            y0 = torch.randint(4, H - s - 4 + 1, (len(x),), device=x.device)
            x0 = torch.randint(4, W - s - 4 + 1, (len(x),), device=x.device)
            ar = torch.arange(s, device=x.device)
            nhwc = out.permute(0, 2, 3, 1)
            nhwc[torch.arange(len(x), device=x.device)[:, None, None], (y0[:, None] + ar)[:, :, None],
                 (x0[:, None] + ar)[:, None, :]] = pat.permute(0, 2, 3, 1)
            return out
        quad = F.adaptive_avg_pool2d(self.to_pos(h), 2).flatten(1)  # per-quadrant activation of this image
        corner = (quad - quad.mean(1, keepdim=True)).argmax(1)
        for c in range(4):
            idx = (corner == c).nonzero().squeeze(1)
            if len(idx) == 0:
                continue
            r = slice(0, s) if c < 2 else slice(-s, None)
            col = slice(0, s) if c % 2 == 0 else slice(-s, None)
            out[idx, :, r, col] = pat[idx]
        return out
