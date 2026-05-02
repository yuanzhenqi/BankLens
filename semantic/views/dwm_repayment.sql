SELECT
    r.loan_id || '_' || CAST(r.period_no AS VARCHAR)                        AS repay_id,
    r.loan_id,
    d.cust_id,
    r.repayment_date                                                        AS repay_date,
    r.amount                                                                AS repay_amount,
    strftime(r.repayment_date, '%Y-%m')                                     AS repay_month,
    d.disbursement_date,
    d.disbursement_amount,
    date_diff('day',   d.disbursement_date, r.repayment_date)               AS days_since_disbursement,
    date_diff('month', d.disbursement_date, r.repayment_date)               AS mob,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level
FROM dwd_repayment_record r
JOIN dwm_disbursement     d USING (loan_id)
