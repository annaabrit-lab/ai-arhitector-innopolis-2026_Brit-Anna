CREATE OR REPLACE VIEW v_credit_risk_features AS
WITH bounds AS (
    SELECT COALESCE(
        (SELECT MAX(due_date) FROM loan_payments),
        (SELECT MAX(transaction_timestamp)::date FROM transactions)
    ) AS as_of_date
),
emp_ranked AS (
    SELECT
        e.customer_id,
        e.employment_status_id,
        es.status_name AS employment_status,
        e.annual_income,
        e.valid_from,
        e.valid_to,
        ROW_NUMBER() OVER (
            PARTITION BY e.customer_id
            ORDER BY COALESCE(e.valid_to, DATE '9999-12-31') DESC, e.valid_from DESC
        ) AS rn
    FROM customer_employment e
    LEFT JOIN employment_statuses es
        ON es.employment_status_id = e.employment_status_id
),
emp AS (
    SELECT
        er.customer_id,
        er.employment_status_id,
        er.employment_status,
        er.annual_income,
        ROUND(er.annual_income / 12.0, 2) AS monthly_income,
        ROUND(
            (COALESCE(er.valid_to, b.as_of_date) - er.valid_from) / 30.4375
        ) AS tenure_months
    FROM emp_ranked er
    CROSS JOIN bounds b
    WHERE er.rn = 1
),
loans_agg AS (
    SELECT
        l.customer_id,
        COUNT(DISTINCT l.loan_id) AS num_active_loans,
        COALESCE(SUM(l.principal_amount), 0) AS total_principal,
        COALESCE(AVG(l.interest_rate), 0) AS avg_interest_rate
    FROM loans l
    LEFT JOIN loan_statuses ls
        ON ls.loan_status_id = l.loan_status_id
    WHERE ls.status_name = 'Active'
    GROUP BY l.customer_id
),
dti_agg AS (
    SELECT
        l.customer_id,
        COALESCE(SUM(
            COALESCE(lp.principal_amount, 0)
          + COALESCE(lp.interest_amount, 0)
          + COALESCE(lp.late_fee_amount, 0)
        ), 0) AS monthly_payments
    FROM loans l
    JOIN loan_payments lp
        ON lp.loan_id = l.loan_id
    CROSS JOIN bounds b
    WHERE lp.due_date > b.as_of_date - INTERVAL '1 month'
      AND lp.due_date <= b.as_of_date
    GROUP BY l.customer_id
),
tx_agg AS (
    SELECT
        a.customer_id,
        SUM(t.transaction_amount) AS total_tx_amount,
        SUM(CASE
            WHEN tt.type_name IN ('Cash Withdrawal', 'ATM Withdrawal')
              OR tt.type_name ILIKE '%cash%withdraw%'
            THEN t.transaction_amount ELSE 0
        END) AS cash_withdrawal_amount,
        SUM(CASE
            WHEN ch.channel_name = 'Mobile Banking' THEN 1
            ELSE 0
        END) AS mobile_tx_cnt,
        COUNT(t.transaction_id) AS total_tx_cnt
    FROM transactions t
    JOIN accounts a
        ON a.account_id = t.account_id
    CROSS JOIN bounds b
    LEFT JOIN transaction_types tt
        ON tt.transaction_type_id = t.transaction_type_id
    LEFT JOIN channels ch
        ON ch.channel_id = t.channel_id
    WHERE t.transaction_timestamp::date > b.as_of_date - INTERVAL '12 months'
      AND t.transaction_timestamp::date <= b.as_of_date
    GROUP BY a.customer_id
),
default_agg AS (
    SELECT
        l.customer_id,
        MAX(CASE
            WHEN lps.status_name ILIKE '%overdue%'
              OR COALESCE(lp.late_fee_amount, 0) > 0
            THEN 1 ELSE 0
        END) AS is_default
    FROM loans l
    LEFT JOIN loan_payments lp
        ON lp.loan_id = l.loan_id
    LEFT JOIN loan_payment_statuses lps
        ON lps.payment_status_id = lp.payment_status_id
    GROUP BY l.customer_id
)
SELECT
    c.customer_id,
    EXTRACT(YEAR FROM AGE(b.as_of_date, c.date_of_birth)) AS age,
    e.employment_status_id,
    e.employment_status,
    e.monthly_income,
    e.tenure_months,
    COALESCE(la.num_active_loans, 0) AS num_active_loans,
    COALESCE(la.total_principal, 0) AS total_principal,
    COALESCE(la.avg_interest_rate, 0) AS avg_interest_rate,
    CASE
        WHEN e.monthly_income IS NULL OR e.monthly_income = 0 THEN NULL
        WHEN COALESCE(d.monthly_payments, 0) = 0 THEN NULL
        ELSE d.monthly_payments / e.monthly_income
    END AS debt_to_income_ratio,
    CASE
        WHEN COALESCE(t.total_tx_amount, 0) = 0 THEN NULL
        ELSE t.cash_withdrawal_amount / t.total_tx_amount
    END AS cash_withdrawal_share,
    CASE
        WHEN COALESCE(t.total_tx_cnt, 0) = 0 THEN NULL
        ELSE t.mobile_tx_cnt::numeric / t.total_tx_cnt
    END AS mobile_app_share,
    COALESCE(df.is_default, 0) AS is_default
FROM customers c
CROSS JOIN bounds b
LEFT JOIN emp e ON e.customer_id = c.customer_id
LEFT JOIN loans_agg la ON la.customer_id = c.customer_id
LEFT JOIN dti_agg d ON d.customer_id = c.customer_id
LEFT JOIN tx_agg t ON t.customer_id = c.customer_id
LEFT JOIN default_agg df ON df.customer_id = c.customer_id;

SELECT COUNT(*) FILTER (WHERE num_active_loans > 0) AS with_loans,
       COUNT(*) FILTER (WHERE cash_withdrawal_share > 0) AS with_cash,
       COUNT(*) FILTER (WHERE mobile_app_share > 0) AS with_mobile,
       AVG(is_default) AS default_rate
FROM v_credit_risk_features;