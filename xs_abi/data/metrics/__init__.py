"""Phase 4a: per-metric SQL composer 子包.

每个 metric 一个模块，导出 compose(intent: ParsedIntent) -> str.
COMPOSERS dict 是 sql_composer.compose_a 的 dispatch 表.
"""
from xs_abi.data.metrics.apply_count import compose as _apply_count
from xs_abi.data.metrics.approval_rate import compose as _approval_rate
from xs_abi.data.metrics.avg_loan_amount import compose as _avg_loan_amount
from xs_abi.data.metrics.collection_case_count import compose as _collection_case_count
from xs_abi.data.metrics.disbursement_customer_count import compose as _disbursement_customer_count
from xs_abi.data.metrics.first_disbursement_customer_count import compose as _first_disbursement_customer_count
from xs_abi.data.metrics.collection_recovery_rate import compose as _collection_recovery_rate
from xs_abi.data.metrics.customer_count import compose as _customer_count
from xs_abi.data.metrics.model_ks import compose as _model_ks
from xs_abi.data.metrics.model_psi import compose as _model_psi
from xs_abi.data.metrics.new_customer_count import compose as _new_customer_count
from xs_abi.data.metrics.new_loan_amount import compose as _new_loan_amount
from xs_abi.data.metrics.overdue_rate_m1 import compose as _overdue_rate_m1
from xs_abi.data.metrics.overdue_rate_m3 import compose as _overdue_rate_m3
from xs_abi.data.metrics.principal_balance import compose as _principal_balance
from xs_abi.data.metrics.reject_rate import compose as _reject_rate
from xs_abi.data.metrics.strategy_hit_rate import compose as _strategy_hit_rate
from xs_abi.data.metrics.vintage_d1plus_rate import compose as _vintage_d1plus_rate
from xs_abi.data.metrics.vintage_d30plus_rate import compose as _vintage_d30plus_rate
from xs_abi.data.metrics.vintage_d7plus_rate import compose as _vintage_d7plus_rate
from xs_abi.data.metrics.fpd_d1_count import compose as _fpd_d1_count
from xs_abi.data.metrics.fpd_d7_count import compose as _fpd_d7_count
from xs_abi.data.metrics.fpd_d30_count import compose as _fpd_d30_count
from xs_abi.data.metrics.fpd_d1_rate import compose as _fpd_d1_rate
from xs_abi.data.metrics.fpd_d7_rate import compose as _fpd_d7_rate
from xs_abi.data.metrics.fpd_d30_rate import compose as _fpd_d30_rate
from xs_abi.data.metrics.current_overdue_count import compose as _current_overdue_count
from xs_abi.data.metrics.overdue_balance import compose as _overdue_balance
from xs_abi.data.metrics.credit_grant_amount import compose as _credit_grant_amount
from xs_abi.data.metrics.credit_grant_count import compose as _credit_grant_count
from xs_abi.data.metrics.credit_utilization import compose as _credit_utilization
from xs_abi.data.metrics.credit_rule_coverage_rate import compose as _credit_rule_coverage_rate
from xs_abi.data.metrics.credit_rule_hit_count import compose as _credit_rule_hit_count
from xs_abi.data.metrics.customer_rating_count import compose as _customer_rating_count
from xs_abi.data.metrics.customer_rating_distribution import compose as _customer_rating_distribution
from xs_abi.data.metrics.fraud_block_rate import compose as _fraud_block_rate
from xs_abi.data.metrics.fraud_detection_count import compose as _fraud_detection_count
from xs_abi.data.metrics.fraud_score_avg import compose as _fraud_score_avg
from xs_abi.data.metrics.reject_reason_count import compose as _reject_reason_count
from xs_abi.data.metrics.feature_count import compose as _feature_count
from xs_abi.data.metrics.model_active_count import compose as _model_active_count
from xs_abi.data.metrics.model_decision_share import compose as _model_decision_share

COMPOSERS = {
    "avg_loan_amount": _avg_loan_amount,
    "disbursement_customer_count": _disbursement_customer_count,
    "first_disbursement_customer_count": _first_disbursement_customer_count,
    "overdue_rate_m1": _overdue_rate_m1,
    "overdue_rate_m3": _overdue_rate_m3,
    "principal_balance": _principal_balance,
    "new_loan_amount": _new_loan_amount,
    "approval_rate": _approval_rate,
    "reject_rate": _reject_rate,
    "model_ks": _model_ks,
    "model_v2_ks": _model_ks,  # 临时双名兼容，下版删
    "model_psi": _model_psi,
    "collection_recovery_rate": _collection_recovery_rate,
    "collection_case_count": _collection_case_count,
    "apply_count": _apply_count,
    "strategy_hit_rate": _strategy_hit_rate,
    "customer_count": _customer_count,
    "new_customer_count": _new_customer_count,
    "vintage_d1plus_rate": _vintage_d1plus_rate,
    "vintage_d30plus_rate": _vintage_d30plus_rate,
    "vintage_d7plus_rate": _vintage_d7plus_rate,
    "fpd_d1_count": _fpd_d1_count,
    "fpd_d7_count": _fpd_d7_count,
    "fpd_d30_count": _fpd_d30_count,
    "fpd_d1_rate": _fpd_d1_rate,
    "fpd_d7_rate": _fpd_d7_rate,
    "fpd_d30_rate": _fpd_d30_rate,
    "current_overdue_count": _current_overdue_count,
    "overdue_balance": _overdue_balance,
    "credit_grant_amount": _credit_grant_amount,
    "credit_grant_count": _credit_grant_count,
    "credit_utilization": _credit_utilization,
    "credit_rule_coverage_rate": _credit_rule_coverage_rate,
    "credit_rule_hit_count": _credit_rule_hit_count,
    "customer_rating_count": _customer_rating_count,
    "customer_rating_distribution": _customer_rating_distribution,
    "fraud_block_rate": _fraud_block_rate,
    "fraud_detection_count": _fraud_detection_count,
    "fraud_score_avg": _fraud_score_avg,
    "reject_reason_count": _reject_reason_count,
    "feature_count": _feature_count,
    "model_active_count": _model_active_count,
    "model_decision_share": _model_decision_share,
}

__all__ = ["COMPOSERS"]
