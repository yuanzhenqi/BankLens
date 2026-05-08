SELECT
    g.grant_id, g.cust_id, g.product_type,
    g.credit_limit, g.used_amount,
    (g.credit_limit - g.used_amount)                                          AS available_amount,
    CASE WHEN g.credit_limit > 0
         THEN g.used_amount * 1.0 / g.credit_limit
         ELSE 0
    END                                                                       AS utilization_rate,
    g.grant_date, g.expire_date, g.status,
    strftime(g.grant_date, '%Y-%m')                                           AS grant_month,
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
    -- Phase 4g 新字段
    lr.grade                                                                  AS rating_grade
FROM dwd_credit_grant g
LEFT JOIN dim_customer c  USING (cust_id)
LEFT JOIN (
    SELECT cust_id, product_type, grade
    FROM dwd_customer_rating
    WHERE expire_date IS NULL
) lr ON g.cust_id = lr.cust_id AND g.product_type = lr.product_type
