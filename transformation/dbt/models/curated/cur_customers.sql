SELECT
    TRIM(customer_id) AS customer_id,
    INITCAP(TRIM(city)) AS city,
    INITCAP(TRIM(gender)) AS gender,
    CAST(senior_citizen AS BOOL) AS is_senior_citizen,
    CAST(tenure_months AS INT64) AS tenure_months,
    CASE
        WHEN LOWER(TRIM(contract)) IN ('month-to-month', 'one year', 'two year') THEN INITCAP(TRIM(contract))
        ELSE 'Unknown'
    END AS contract_type,
    TRIM(payment_method) AS payment_method,
    TRIM(plan_code) AS plan_code,
    CAST(monthly_price_mad AS FLOAT64) AS monthly_price_mad,
    CASE
        WHEN LOWER(TRIM(status)) IN ('active', 'churned') THEN LOWER(TRIM(status))
        ELSE 'unknown'
    END AS status,
    TIMESTAMP(last_changed_at) AS last_changed_at,
    event_date,
    _ingested_at,
    _source_file
FROM {{ source('raw', 'customers') }}
WHERE event_date = DATE('{{ env_var("DBT_RUN_DATE", var("run_date")) }}')
  AND monthly_price_mad >= 0
  AND LOWER(TRIM(status)) IN ('active', 'churned')