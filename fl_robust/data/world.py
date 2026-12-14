from dataclasses import dataclass

import numpy as np
import torch

from fl_robust.data.datasets import dirichlet_partition, load_gtsrb


@dataclass
class World:
    Xtr: torch.Tensor      # all training images (clients' pool + root), on device
    ytr: torch.Tensor
    Xte: torch.Tensor
    yte: torch.Tensor
    parts: list            # per-client index tensors into Xtr (root excluded)
    root: torch.Tensor     # server's clean root-set indices into Xtr (carved from TRAIN, never test)
    by_class: dict         # class -> index tensor of non-root training images (attacker's photo pool)
    mean: torch.Tensor
    std: torch.Tensor
    device: str


def build_world(seed, n_clients=20, alpha=0.5, root_frac=0.02, device="cuda", root_dir="data_cache"):
    """GTSRB (HF mirror tanganke/gtsrb, 32x32). The server's root set is a stratified `root_frac` of the TRAIN split
    (>=3 images/class); clients get a Dirichlet(alpha) label-skew split of the rest; the test split is untouched."""
    Xtr, ytr, Xte, yte = load_gtsrb(root_dir)
    rng = np.random.default_rng(10_000 + seed)
    y = ytr.numpy()
    root = []
    for c in np.unique(y):
        ids = np.where(y == c)[0]
        root += rng.choice(ids, max(3, int(round(root_frac * len(ids)))), replace=False).tolist()
    root = np.array(sorted(root))
    rest = np.setdiff1d(np.arange(len(y)), root)
    parts = [torch.tensor(rest[np.array(p, dtype=int)], device=device) for p in dirichlet_partition(y[rest], n_clients, alpha, seed)]
    by_class = {int(c): torch.tensor(rest[y[rest] == c], device=device) for c in np.unique(y)}
    mean, std = Xtr.mean((0, 2, 3)), Xtr.std((0, 2, 3))
    return World(Xtr.to(device), ytr.to(device), Xte.to(device), yte.to(device), parts, torch.tensor(root, device=device),
                 by_class, mean.to(device), std.to(device), device)
