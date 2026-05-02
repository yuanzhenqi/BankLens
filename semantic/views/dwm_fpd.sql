WITH fpd_dates AS (
    SELECT
        loan_id,
        ANY_VALUE(cust_id)            AS cust_id,
        ANY_VALUE(disbursement_date)  AS disbursement_date,
        MIN(CASE WHEN overdue_days >= 1  THEN stat_date END) AS first_fpd1_date,
        MIN(CASE WHEN overdue_days >= 7  THEN stat_date END) AS first_fpd7_date,
        MIN(CASE WHEN overdue_days >= 30 THEN stat_date END) AS first_fpd30_date
    FROM dws_loan_daily_snapshot
    GROUP BY loan_id
)
SELECT
    f.loan_id, f.cust_id,
    f.disbursement_date,
    strftime(f.disbursement_date, '%Y-%m')                                  AS disbursement_month,
    f.first_fpd1_date,
    f.first_fpd7_date,
    f.first_fpd30_date,
    date_diff('month', f.disbursement_date, f.first_fpd1_date)              AS mob_at_fpd1,
    date_diff('month', f.disbursement_date, f.first_fpd7_date)              AS mob_at_fpd7,
    date_diff('month', f.disbursement_date, f.first_fpd30_date)             AS mob_at_fpd30,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level,
    d.credit_score_bin
FROM fpd_dates f
LEFT JOIN dwm_disbursement d USING (loan_id)
