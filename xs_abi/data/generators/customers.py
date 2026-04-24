"""客户维度生成."""
from __future__ import annotations

# RNG consumption order is part of the public contract for deterministic
# reproducibility. Do NOT reorder existing draws; appending new draws at
# the end is OK. Any refactor that changes order silently invalidates all
# golden/ground-truth data downstream.

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_customers(cfg: SeedConfig, rng: np.random.Generator) -> pd.DataFrame:
    n = cfg.customer_count
    cust_ids = [f"C{i:07d}" for i in range(n)]
    ages = rng.normal(cfg.customer.age_mean, cfg.customer.age_std, n).clip(18, 70).round().astype(int)
    genders = rng.choice(["M", "F"], n, p=list(cfg.customer.gender_ratio))
    city_idx = rng.integers(0, len(cfg.customer.cities), n)
    cities = [cfg.customer.cities[i][0] for i in city_idx]
    provinces = [cfg.customer.cities[i][1] for i in city_idx]
    income_levels = rng.choice(
        cfg.customer.income_levels, n, p=cfg.customer.income_weights
    )
    credit_score_bins = rng.integers(0, 5, n)
    days_before = rng.integers(0, 730, n)
    register_dates = [cfg.date_start - timedelta(days=int(d)) for d in days_before]
    return pd.DataFrame({
        "cust_id": cust_ids,
        "age": ages,
        "gender": genders,
        "city": cities,
        "province": provinces,
        "income_level": income_levels,
        "credit_score_bin": credit_score_bins,
        "register_date": register_dates,
    })
