"""产品维度生成."""
from __future__ import annotations

import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_products(cfg: SeedConfig) -> pd.DataFrame:
    return pd.DataFrame([p.model_dump() for p in cfg.products])
