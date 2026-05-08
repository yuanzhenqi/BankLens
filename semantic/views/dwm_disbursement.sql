WITH first_loan AS (
    SELECT
        loan_id,
        cust_id,
        ROW_NUMBER() OVER (
            PARTITION BY cust_id ORDER BY disbursement_date, loan_id
        ) AS loan_seq
    FROM (
        SELECT DISTINCT loan_id, cust_id, disbursement_date
        FROM dws_loan_daily_snapshot
    )
),
-- MOB-0 snapshot: earliest stat_date per loan (放款当月月末快照)
disb AS (
    SELECT DISTINCT
        s.loan_id, s.cust_id,
        s.disbursement_date,
        s.loan_amount AS disbursement_amount,
        s.loan_status,
        s.term_months,
        s.apr AS interest_rate,
        s.product_type,
        s.channel,
        s.region
    FROM dws_loan_daily_snapshot s
    INNER JOIN (
        SELECT loan_id, MIN(stat_date) AS mob0_date
        FROM dws_loan_daily_snapshot
        GROUP BY loan_id
    ) mob0 ON s.loan_id = mob0.loan_id AND s.stat_date = mob0.mob0_date
)
SELECT
    d.loan_id, d.cust_id,
    d.disbursement_date,
    d.disbursement_amount,
    strftime(d.disbursement_date, '%Y-%m')                                  AS disbursement_month,
    strftime(d.disbursement_date, '%Y') || '-Q' ||
        CAST(EXTRACT(QUARTER FROM d.disbursement_date) AS VARCHAR)          AS disbursement_quarter,
    d.loan_status, d.term_months, d.interest_rate,
    d.product_type, p.product_name,
    d.channel,
    CASE
      WHEN c.age < 25         THEN '<25'
      WHEN c.age < 35         THEN '25-35'
      WHEN c.age < 45         THEN '35-45'
      WHEN c.age < 55         THEN '45-55'
      ELSE '55+'
    END                                                                     AS age_bin,
    c.gender,
    d.region,
    c.income_level,
    CAST(c.credit_score_bin AS VARCHAR)                                     AS credit_score_bin,
    (fl.loan_seq = 1)                                                       AS is_first_loan
FROM disb d
LEFT JOIN dim_customer c USING (cust_id)
LEFT JOIN dim_product  p USING (product_type)
LEFT JOIN first_loan   fl USING (loan_id, cust_id)
