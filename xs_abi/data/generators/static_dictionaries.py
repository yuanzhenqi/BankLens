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


REJECT_REASONS = pd.DataFrame([
    {"reason_code": "RR_INCOME_LOW",   "reason_desc": "收入不足",     "category": "额度类",   "severity": "SOFT", "effective_date": "2024-01-01"},
    {"reason_code": "RR_DTI_HIGH",     "reason_desc": "负债比过高",   "category": "额度类",   "severity": "SOFT", "effective_date": "2024-01-01"},
    {"reason_code": "RR_AGE_OUT",      "reason_desc": "年龄不符",     "category": "评级类",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_SCORE_LOW",    "reason_desc": "信用分过低",   "category": "评级类",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_OVERDUE_HIST", "reason_desc": "历史逾期",     "category": "评级类",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_FRAUD",        "reason_desc": "反欺诈拦截",   "category": "反欺诈",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_DEVICE_RISK",  "reason_desc": "设备风险",     "category": "反欺诈",   "severity": "SOFT", "effective_date": "2024-01-01"},
    {"reason_code": "RR_BLACKLIST",    "reason_desc": "黑名单",       "category": "黑名单",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_DUPLICATE",    "reason_desc": "重复申请",     "category": "黑名单",   "severity": "HARD", "effective_date": "2024-01-01"},
    {"reason_code": "RR_DOC_FAIL",     "reason_desc": "材料审核失败", "category": "其他",     "severity": "SOFT", "effective_date": "2024-01-01"},
    {"reason_code": "RR_TIMEOUT",      "reason_desc": "审批超时",     "category": "其他",     "severity": "SOFT", "effective_date": "2024-01-01"},
    {"reason_code": "RR_OTHER",        "reason_desc": "其他",         "category": "其他",     "severity": "SOFT", "effective_date": "2024-01-01"},
])


def get_reject_reasons() -> pd.DataFrame:
    df = REJECT_REASONS.copy()
    df["effective_date"] = pd.to_datetime(df["effective_date"]).dt.date
    return df
