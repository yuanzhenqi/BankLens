from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from xs_abi.data.config import SeedConfig, load_config


def test_load_real_config():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert cfg.seed == 42
    assert cfg.date_start == date(2024, 7, 1)
    assert cfg.date_end == date(2026, 4, 22)
    assert cfg.customer_count == 10_000
    assert cfg.default_hazard.peak_level == pytest.approx(0.004)
    assert len(cfg.products) == 3


def test_multipliers_have_three_products():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert set(cfg.default_hazard.product_multipliers.keys()) == {"CC", "CL", "AUTO"}


def test_collection_recovery_rate_sums_sensibly():
    cfg = load_config(Path("semantic/config/seed.yml"))
    r = cfg.collection_transition.recovery_rate
    assert r["M1"] > r["M2"] > r["M3"]  # 业务规律：M1 催回最易


def test_extra_key_rejected(tmp_path: Path):
    """extra='forbid' 应拒绝未知字段."""
    from pydantic import ValidationError
    p = tmp_path / "bad.yml"
    # 复制真实 config 再追加非法字段
    real = Path("semantic/config/seed.yml").read_text(encoding="utf-8")
    p.write_text(real + "\nunknown_field: 42\n")
    with pytest.raises(ValidationError):
        load_config(p)


def test_missing_required_key_rejected(tmp_path: Path):
    """缺必填字段应 raise."""
    from pydantic import ValidationError
    p = tmp_path / "bad.yml"
    p.write_text("seed: 1\n")  # 缺所有其他字段
    with pytest.raises(ValidationError):
        load_config(p)


def test_gender_ratio_must_sum_to_one(tmp_path: Path):
    """gender_ratio 和不等于 1 应 raise."""
    from pydantic import ValidationError
    import yaml as yaml_mod
    real = yaml_mod.safe_load(Path("semantic/config/seed.yml").read_text(encoding="utf-8"))
    real["customer"]["gender_ratio"] = [0.5, 0.3]  # 和为 0.8
    p = tmp_path / "bad.yml"
    p.write_text(yaml_mod.safe_dump(real, allow_unicode=True))
    with pytest.raises(ValidationError):
        load_config(p)


def test_date_end_must_be_after_date_start(tmp_path: Path):
    """date_end <= date_start 应 raise."""
    from pydantic import ValidationError
    import yaml as yaml_mod
    real = yaml_mod.safe_load(Path("semantic/config/seed.yml").read_text(encoding="utf-8"))
    real["date_start"] = "2026-01-01"
    real["date_end"] = "2025-01-01"
    p = tmp_path / "bad.yml"
    p.write_text(yaml_mod.safe_dump(real, allow_unicode=True))
    with pytest.raises(ValidationError):
        load_config(p)


def test_score_bin_multipliers_must_be_length_5(tmp_path: Path):
    """score_bin_multipliers 必须是 5 个."""
    from pydantic import ValidationError
    import yaml as yaml_mod
    real = yaml_mod.safe_load(Path("semantic/config/seed.yml").read_text(encoding="utf-8"))
    real["default_hazard"]["score_bin_multipliers"] = [1.0, 2.0, 3.0]  # 只有 3 个
    p = tmp_path / "bad.yml"
    p.write_text(yaml_mod.safe_dump(real, allow_unicode=True))
    with pytest.raises(ValidationError):
        load_config(p)
