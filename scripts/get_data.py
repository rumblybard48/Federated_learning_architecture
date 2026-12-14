"""Download GTSRB from the Hugging Face mirror tanganke/gtsrb into data_cache/gtsrb_hf/{train,test}.parquet,
the layout fl_robust/data/datasets.py reads.  python scripts/get_data.py"""
from pathlib import Path

import pandas as pd
from huggingface_hub import snapshot_download

root = Path(__file__).resolve().parents[1]
out = root / "data_cache" / "gtsrb_hf"
out.mkdir(parents=True, exist_ok=True)
snap = Path(snapshot_download("tanganke/gtsrb", repo_type="dataset", allow_patterns=["*.parquet"]))
for split in ("train", "test"):
    files = sorted(p for p in snap.rglob("*.parquet") if p.name.startswith(split) or p.parent.name == split)
    if not files:
        raise SystemExit(f"no {split} parquet files found under {snap}")
    pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).to_parquet(out / f"{split}.parquet")
    print(split, "->", out / f"{split}.parquet")
