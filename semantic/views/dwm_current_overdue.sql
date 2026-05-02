WITH latest AS (
    SELECT
        loan_id,
        MAX(stat_date) AS snapshot_date
    FROM dws_loan_daily_snapshot
    WHERE loan_status IN ('NORMAL', 'OVERDUE')
    GROUP BY loan_id
),
snap AS (
    SELECT
        s.loan_id,
        s.cust_id,
        s.stat_date AS snapshot_date,
        s.overdue_days,
        s.principal_balance,
        CASE WHEN s.overdue_days > 0 THEN s.principal_balance ELSE 0 END AS overdue_balance
    FROM dws_loan_daily_snapshot s
    JOIN latest l ON s.loan_id = l.loan_id AND s.stat_date = l.snapshot_date
)
SELECT
    snap.loan_id, snap.cust_id,
    snap.snapshot_date,
    (snap.overdue_days > 0)            AS is_currently_overdue,
    snap.overdue_days,
    snap.overdue_balance,
    snap.principal_balance,
    CASE
      WHEN snap.overdue_days = 0       THEN 'M0'
      WHEN snap.overdue_days <= 30     THEN 'M1'
      WHEN snap.overdue_days <= 60     THEN 'M2'
      WHEN snap.overdue_days <= 90     THEN 'M3'
      ELSE 'M3+'
    END                                AS overdue_stage_basic,
    CASE
      WHEN snap.overdue_days = 0       THEN 'M0'
      WHEN snap.overdue_days <= 30     THEN 'M1'
      WHEN snap.overdue_days <= 60     THEN 'M2'
      WHEN snap.overdue_days <= 90     THEN 'M3'
      WHEN snap.overdue_days <= 120    THEN 'M4'
      WHEN snap.overdue_days <= 150    THEN 'M5'
      ELSE 'M6+'
    END                                AS overdue_stage_fine,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level
FROM snap
LEFT JOIN dwm_disbursement d USING (loan_id)
