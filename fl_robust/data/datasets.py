import numpy as np
import torch

NUM_CLASSES = 43
IMG = 32


def load_gtsrb(root):
    """GTSRB (Hugging Face mirror tanganke/gtsrb parquet files in <root>/gtsrb_hf) as float tensors
    in [0,1], shape (N,3,32,32). Cached as <root>/gtsrb32.pt. Returns (Xtr, ytr, Xte, yte)."""
    import io
    from pathlib import Path

    import pandas as pd
    from PIL import Image

    cache = Path(root) / "gtsrb32.pt"
    if cache.exists():
        return torch.load(cache)
    out = []
    for split in ("train", "test"):
        df = pd.read_parquet(Path(root) / "gtsrb_hf" / f"{split}.parquet")
        xs = [torch.from_numpy(np.asarray(Image.open(io.BytesIO(d["bytes"])).convert("RGB").resize((IMG, IMG)))) for d in df["image"]]
        out += [torch.stack(xs).permute(0, 3, 1, 2).float().div(255), torch.tensor(df["label"].values)]
    torch.save(tuple(out), cache)
    return tuple(out)


def synthetic(n_train=4000, n_test=1000, seed=0):
    """Class-conditional random images; lets the pipeline run without downloading GTSRB."""
    g = torch.Generator().manual_seed(seed)
    protos = torch.rand(NUM_CLASSES, 3, IMG, IMG, generator=g)

    def make(n):
        y = torch.randint(0, NUM_CLASSES, (n,), generator=g)
        x = protos[y] * 0.7 + 0.3 * torch.rand(n, 3, IMG, IMG, generator=g)
        return x.clamp(0, 1), y

    return (*make(n_train), *make(n_test))


def dirichlet_partition(y, n_clients, alpha, seed=0):
    """Label-skew split; small alpha = more non-IID. alpha=None gives an IID split."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    if alpha is None:
        return [a.tolist() for a in np.array_split(rng.permutation(len(y)), n_clients)]
    idx = [[] for _ in range(n_clients)]
    for c in np.unique(y):
        ids = rng.permutation(np.where(y == c)[0])
        p = rng.dirichlet([alpha] * n_clients)
        cuts = (np.cumsum(p) * len(ids)).astype(int)[:-1]
        for k, part in enumerate(np.split(ids, cuts)):
            idx[k] += part.tolist()
    return idx
