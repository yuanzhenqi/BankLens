"""Vintage SQL builder — cumulative ever delinquent (cohort × MOB × optional segment).

设计：3 个 vintage metric (D1+/D7+/D30+) 共享此 builder，通过 dpd_threshold 参数化.
SQL 形态：window function MAX over loan_id × mob，输出 6 列 [cohort, mob, segment,
dpd_rate, cohort_amount, cohort_count].
"""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import UnsupportedDimensions

_VALID_SEGMENT_DIMS = ("channel", "product_type", "income_level", "credit_score_bin")


@dataclass(frozen=True)
class VintageSpec:
    """Vintage metric 描述：name + dpd 阈值."""
    name: str
    dpd_threshold: int  # 1 / 7 / 30


def build_vintage_sql(spec: VintageSpec, intent: ParsedIntent) -> str:
    """构造 vintage SQL.

    intent.dimensions 含 segment dim → 走客群拆 GROUP BY；不含 → segment='all'.
    抛 UnsupportedDimensions：dim 不在白名单.
    """
    segment_dim: str | None = None
    if intent.dimensions:
        # 1. 先校验所有 dim 都在白名单（任何非法立即报错）
        for d in intent.dimensions:
            if d not in _VALID_SEGMENT_DIMS:
                raise UnsupportedDimensions(
                    f"{spec.name} 不支持按 {d} 拆分（valid_segment_dims={_VALID_SEGMENT_DIMS}）"
                )
        # 2. PoC 阶段只支持单 segment dim — 多 dim 显式报错（不静默丢弃）
        if len(intent.dimensions) > 1:
            raise UnsupportedDimensions(
                f"{spec.name} 暂不支持多 segment 维度，收到 {len(intent.dimensions)} 个: {intent.dimensions}"
            )
        segment_dim = intent.dimensions[0]

    K = spec.dpd_threshold

    if segment_dim:
        if segment_dim in ("channel", "product_type"):
            customer_join_clause = ""
            customer_seg_ref = f"dws_loan_daily_snapshot.{segment_dim}"
        else:
            customer_join_clause = "\n        JOIN dim_customer ON dim_customer.cust_id = dws_loan_daily_snapshot.cust_id"
            customer_seg_ref = f"dim_customer.{segment_dim}"
    else:
        customer_join_clause = ""
        customer_seg_ref = "'all'"

    sql = f"""
WITH loan_mob_max_dpd AS (
    SELECT
        dws_loan_daily_snapshot.loan_id,
        DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date) AS cohort,
        EXTRACT(YEAR FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) AS mob,
        MAX(dws_loan_daily_snapshot.overdue_days) AS max_dpd_in_mob,
        MAX({customer_seg_ref}) AS segment
    FROM dws_loan_daily_snapshot{customer_join_clause}
    WHERE dws_loan_daily_snapshot.loan_status IN ('NORMAL', 'OVERDUE')
        AND EXTRACT(YEAR FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) BETWEEN 0 AND 24
    GROUP BY dws_loan_daily_snapshot.loan_id,
             DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date),
             mob
),
loan_ever_delinquent AS (
    SELECT
        loan_id,
        cohort,
        mob,
        segment,
        MAX(CASE WHEN max_dpd_in_mob >= {K} THEN 1 ELSE 0 END)
            OVER (PARTITION BY loan_id ORDER BY mob
                  ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS ever_delinquent
    FROM loan_mob_max_dpd
),
cohort_loans AS (
    -- 用 DISTINCT loan_id pattern 确保 cohort universe 与 numerator 同 loan 群
    -- （若用 WHERE stat_date = disbursement_date 过滤，造数侧只 ~3.5% 贷款有 disbursement-date 快照
    --  → 分母低估 ~30 倍，dpd_rate > 1）
    SELECT
        cohort,
        segment,
        COUNT(*) AS cohort_loan_count,
        SUM(loan_amount) AS cohort_loan_amount
    FROM (
        SELECT DISTINCT
            dws_loan_daily_snapshot.loan_id,
            DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date) AS cohort,
            {customer_seg_ref} AS segment,
            dws_loan_daily_snapshot.loan_amount
        FROM dws_loan_daily_snapshot{customer_join_clause}
        WHERE dws_loan_daily_snapshot.loan_status IN ('NORMAL', 'OVERDUE')
    ) AS distinct_loans
    GROUP BY cohort, segment
)
SELECT
    led.cohort,
    led.mob,
    led.segment,
    SUM(led.ever_delinquent) * 1.0 / NULLIF(MAX(cl.cohort_loan_count), 0) AS dpd_rate,
    MAX(cl.cohort_loan_amount) AS cohort_amount,
    MAX(cl.cohort_loan_count) AS cohort_count
FROM loan_ever_delinquent led
LEFT JOIN cohort_loans cl ON cl.cohort = led.cohort AND cl.segment = led.segment
GROUP BY led.cohort, led.mob, led.segment
ORDER BY led.cohort, led.mob, led.segment
""".strip()

    return sql
