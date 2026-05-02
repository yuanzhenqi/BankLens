"""静态字典：dim_* 表的预填数据集中加载."""
from __future__ import annotations
import pandas as pd


FRAUD_TYPES = pd.DataFrame([
    {"fraud_type": "DEVICE_REUSE",       "fraud_desc": "设备复用", "category": "设备类", "severity": "HIGH"},
    {"fraud_type": "IP_MISMATCH",        "fraud_desc": "IP 异地", "category": "设备类", "severity": "MEDIUM"},
    {"fraud_type": "ID_FAKE",            "fraud_desc": "身份伪造", "category": "身份类", "severity": "HIGH"},
    {"fraud_type": "ADDRESS_BLACKLIST",  "fraud_desc": "地址黑名单", "category": "身份类", "severity": "HIGH"},
    {"fraud_type": "TRANSACTION_RISK",   "fraud_desc": "交易风险", "category": "行为类", "severity": "MEDIUM"},
    {"fraud_type": "VELOCITY_ABNORMAL",  "fraud_desc": "频次异常", "category": "行为类", "severity": "MEDIUM"},
    {"fraud_type": "OTHER",              "fraud_desc": "其他", "category": "行为类", "severity": "MEDIUM"},
])


def get_fraud_types() -> pd.DataFrame:
    return FRAUD_TYPES.copy()
