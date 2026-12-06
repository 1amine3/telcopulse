SELECT
    TRIM(plan_code) AS plan_code,
    TRIM(name) AS plan_name,
    CAST(monthly_price_mad AS FLOAT64) AS monthly_price_mad,
    CAST(data_gb AS INT64) AS data_gb,
    LOWER(TRIM(type)) AS plan_type,
    event_date,
    _ingested_at,
    _source_file
FROM {{ source('raw', 'plans') }}
WHERE event_date = DATE('{{ env_var("DBT_RUN_DATE", var("run_date")) }}')
  AND monthly_price_mad > 0
  AND LOWER(TRIM(type)) IN ('prepaid', 'postpaid')