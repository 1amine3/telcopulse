SELECT
    plan_code,
    plan_name,
    monthly_price_mad,
    data_gb,
    plan_type
FROM {{ ref('cur_plans') }}