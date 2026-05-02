WITH latest_score AS (
    SELECT apply_id, MAX(score) AS latest_score, MAX(score_bin) AS score_bin
    FROM dwd_model_score
    GROUP BY apply_id
),
strategy AS (
    SELECT apply_id, ANY_VALUE(decision) AS strategy_decision
    FROM dwd_strategy_decision
    GROUP BY apply_id
),
first_apply AS (
    SELECT
        apply_id,
        ROW_NUMBER() OVER (
            PARTITION BY cust_id ORDER BY apply_date, apply_id
        ) AS apply_seq
    FROM dwd_loan_apply
),
latest_rating AS (
    SELECT cust_id, product_type, grade
    FROM dwd_customer_rating
    WHERE expire_date IS NULL
)
SELECT
    a.apply_id, a.cust_id,
    a.apply_date,
    strftime(a.apply_date, '%Y-%m')                                           AS apply_month,
    a.apply_amount,
    a.apply_status,
    s.strategy_decision,
    ls.latest_score,
    CAST(ls.score_bin AS VARCHAR)                                             AS score_bin,
    a.product_type,
    a.channel,
    CASE
      WHEN c.age < 25  THEN '<25'
      WHEN c.age < 35  THEN '25-35'
      WHEN c.age < 45  THEN '35-45'
      WHEN c.age < 55  THEN '45-55'
      ELSE '55+'
    END                                                                       AS age_bin,
    c.gender,
    c.province                                                                AS region,
    c.income_level,
    CAST(c.credit_score_bin AS VARCHAR)                                       AS credit_score_bin,
    (fa.apply_seq = 1)                                                        AS is_first_apply,
    -- Phase 4g 新字段
    fd.fraud_score,
    fd.is_flagged                                                             AS is_fraud_flagged,
    fd.fraud_type,
    rr.reason_code                                                            AS reject_reason_code,
    drr.category                                                              AS reject_reason_category,
    lr.grade                                                                  AS rating_grade
FROM dwd_loan_apply a
LEFT JOIN latest_score ls  USING (apply_id)
LEFT JOIN strategy     s   USING (apply_id)
LEFT JOIN first_apply  fa  USING (apply_id)
LEFT JOIN dim_customer c   USING (cust_id)
LEFT JOIN dwd_fraud_detection fd  USING (apply_id)
LEFT JOIN dwd_reject_reason   rr  USING (apply_id)
LEFT JOIN dim_reject_reason   drr ON rr.reason_code = drr.reason_code
LEFT JOIN latest_rating lr        ON a.cust_id = lr.cust_id AND a.product_type = lr.product_type
