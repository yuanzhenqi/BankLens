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


CREDIT_RULES = pd.DataFrame([
    # 客户准入
    {"rule_id":"CR_AGE_RANGE",      "rule_name":"年龄范围",        "rule_logic":"age >= 22 AND age <= 60",          "threshold":"[22, 60]",  "applies_to_product":"ALL",  "category":"客户准入", "severity":"HARD"},
    {"rule_id":"CR_REGION_ALLOW",   "rule_name":"地区准入",        "rule_logic":"region IN allowed_regions",         "threshold":"5 个省",     "applies_to_product":"ALL",  "category":"客户准入", "severity":"HARD"},
    {"rule_id":"CR_INCOME_FLOOR",   "rule_name":"收入下限",        "rule_logic":"income_level != 'low' OR product != 'AUTO'", "threshold":">=mid", "applies_to_product":"AUTO", "category":"客户准入", "severity":"HARD"},
    # 信用风控
    {"rule_id":"CR_SCORE_THRESHOLD","rule_name":"信用分门槛",      "rule_logic":"credit_score >= threshold[product]","threshold":"CC>=580 / CL>=600 / AUTO>=620","applies_to_product":"ALL","category":"信用风控","severity":"HARD"},
    {"rule_id":"CR_OVERDUE_HIST",   "rule_name":"历史逾期记录",    "rule_logic":"no M2+ overdue in last 12 months",  "threshold":"<= 0 次",   "applies_to_product":"ALL",  "category":"信用风控", "severity":"HARD"},
    {"rule_id":"CR_DTI_LIMIT",      "rule_name":"负债收入比",      "rule_logic":"DTI <= max[product]",               "threshold":"<= 0.5",   "applies_to_product":"ALL",  "category":"信用风控", "severity":"SOFT"},
    {"rule_id":"CR_RATING_FILTER",  "rule_name":"客户评级筛选",    "rule_logic":"rating IN ('A','B','C')",           "threshold":"ABC",      "applies_to_product":"ALL",  "category":"信用风控", "severity":"SOFT"},
    {"rule_id":"CR_QUERY_LIMIT",    "rule_name":"近期征信查询",    "rule_logic":"queries_30d <= max",                "threshold":"<= 5 次",   "applies_to_product":"ALL",  "category":"信用风控", "severity":"SOFT"},
    # 额度规则
    {"rule_id":"CR_LIMIT_FLOOR",    "rule_name":"最低授信额度",    "rule_logic":"computed_limit >= floor[product]",  "threshold":"CC>=5K",   "applies_to_product":"CC",   "category":"额度规则", "severity":"SOFT"},
    {"rule_id":"CR_LIMIT_CEILING",  "rule_name":"最高授信额度",    "rule_logic":"computed_limit <= cap[product]",    "threshold":"AUTO<=500K","applies_to_product":"AUTO","category":"额度规则", "severity":"HARD"},
    {"rule_id":"CR_PRODUCT_TENOR",  "rule_name":"产品期限",        "rule_logic":"requested_term IN allowed[product]","threshold":"product map","applies_to_product":"ALL", "category":"额度规则", "severity":"SOFT"},
    {"rule_id":"CR_FRAUD_BLOCK",    "rule_name":"反欺诈拦截",      "rule_logic":"fraud_score < 0.2",                 "threshold":"< 0.2",     "applies_to_product":"ALL",  "category":"信用风控", "severity":"HARD"},
])

# 把 effective_date / version / owner 一次性补齐为通用值
CREDIT_RULES["effective_date"] = "2024-01-01"
CREDIT_RULES["version"] = "1.0"
CREDIT_RULES["owner"] = "risk_modeling@bank.com"


def get_credit_rules() -> pd.DataFrame:
    df = CREDIT_RULES.copy()
    df["effective_date"] = pd.to_datetime(df["effective_date"]).dt.date
    # 列顺序与 DDL 保持一致（_insert 按位置对齐）
    return df[["rule_id", "rule_name", "rule_logic", "threshold",
               "applies_to_product", "category", "severity",
               "owner", "version", "effective_date"]]


RATING_GRADES = pd.DataFrame([
    # CC（信用卡分期）：分布稍宽
    {"product_type":"CC",  "grade":"A","score_min":750,"score_max":850,"limit_multiplier":1.50,"apr_discount":-0.0200,"description":"优质客群"},
    {"product_type":"CC",  "grade":"B","score_min":650,"score_max":749,"limit_multiplier":1.00,"apr_discount": 0.0000,"description":"标准客群"},
    {"product_type":"CC",  "grade":"C","score_min":550,"score_max":649,"limit_multiplier":0.70,"apr_discount": 0.0100,"description":"次级客群"},
    {"product_type":"CC",  "grade":"D","score_min":300,"score_max":549,"limit_multiplier":0.40,"apr_discount": 0.0300,"description":"高风险客群"},
    # CL（消费贷）：阈值稍高
    {"product_type":"CL",  "grade":"A","score_min":760,"score_max":850,"limit_multiplier":1.50,"apr_discount":-0.0200,"description":"优质客群"},
    {"product_type":"CL",  "grade":"B","score_min":680,"score_max":759,"limit_multiplier":1.00,"apr_discount": 0.0000,"description":"标准客群"},
    {"product_type":"CL",  "grade":"C","score_min":600,"score_max":679,"limit_multiplier":0.70,"apr_discount": 0.0100,"description":"次级客群"},
    {"product_type":"CL",  "grade":"D","score_min":300,"score_max":599,"limit_multiplier":0.40,"apr_discount": 0.0300,"description":"高风险客群"},
    # AUTO（车贷）：最严格
    {"product_type":"AUTO","grade":"A","score_min":770,"score_max":850,"limit_multiplier":1.50,"apr_discount":-0.0200,"description":"优质客群"},
    {"product_type":"AUTO","grade":"B","score_min":700,"score_max":769,"limit_multiplier":1.00,"apr_discount": 0.0000,"description":"标准客群"},
    {"product_type":"AUTO","grade":"C","score_min":620,"score_max":699,"limit_multiplier":0.70,"apr_discount": 0.0100,"description":"次级客群"},
    {"product_type":"AUTO","grade":"D","score_min":300,"score_max":619,"limit_multiplier":0.40,"apr_discount": 0.0300,"description":"高风险客群"},
])


def get_rating_grades() -> pd.DataFrame:
    return RATING_GRADES.copy()
