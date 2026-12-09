SELECT
    {{ dbt_utils.generate_surrogate_key(['customer_id', 'dbt_valid_from']) }} AS customer_sk,
    customer_id,
    city,
    gender,
    is_senior_citizen,
    tenure_months,
    contract_type,
    payment_method,
    plan_code,
    monthly_price_mad,
    status,
    dbt_valid_from AS valid_from,
    COALESCE(dbt_valid_to, TIMESTAMP('9999-12-31 23:59:59')) AS valid_to,
    dbt_valid_to IS NULL AS is_current
FROM {{ ref('snap_customers') }}