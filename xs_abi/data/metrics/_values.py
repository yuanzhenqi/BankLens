"""Per-table 合法值白名单 — 共享给多个 metric 的 SPEC 用，防 SQL 注入."""
from __future__ import annotations

from types import MappingProxyType

# 贷款表（dws_loan_daily_snapshot）合法过滤值
LOAN_FILTER_VALUES = MappingProxyType({
    "product_type": frozenset({"CC", "CL", "AUTO"}),
    "channel": frozenset({"app", "branch", "third_party"}),
    "region": frozenset({"华东", "华中", "华北", "华南", "西南"}),
})

# 放款宽表（dwm_disbursement）合法过滤值（Phase 4f 迁移，含 customer 维度）
DISBURSEMENT_FILTER_VALUES = MappingProxyType({
    "product_type": frozenset({"CC", "CL", "AUTO"}),
    "channel": frozenset({"app", "branch", "third_party"}),
    "region": frozenset({"华东", "华中", "华北", "华南", "西南"}),
    "income_level": frozenset({"low", "mid", "high"}),
    "age_bin": frozenset({"<25", "25-35", "35-45", "45-55", "55+"}),
})

# 申请表（dwd_loan_apply）— 没 region；channel/product_type 同贷款表
APPLY_FILTER_VALUES = MappingProxyType({
    "product_type": frozenset({"CC", "CL", "AUTO"}),
    "channel": frozenset({"app", "branch", "third_party"}),
    "apply_status": frozenset({"APPROVED", "REJECTED", "PENDING"}),
})

# 催收表（dwd_collection_case）
COLLECTION_FILTER_VALUES = MappingProxyType({
    "enter_stage": frozenset({"M1", "M2", "M3"}),
    "product_type": frozenset({"CC", "CL", "AUTO"}),
})

# 客户表合法过滤值
CUSTOMER_FILTER_VALUES = MappingProxyType({
    "gender": frozenset({"M", "F", "OTHER"}),
    "income_level": frozenset({"low", "mid", "high"}),
    "credit_score_bin": frozenset({"1", "2", "3", "4", "5"}),
})

# 模型监控表合法过滤值
MODEL_MONITOR_FILTER_VALUES = MappingProxyType({
    "model_name": frozenset({"model_v1", "model_v2", "model_v3"}),
})
