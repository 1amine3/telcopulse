{% snapshot snap_customers %}

{{
    config(
      target_schema='snapshots',
      unique_key='customer_id',
      strategy='timestamp',
      updated_at='last_changed_at',
      invalidate_hard_deletes=True
    )
}}

SELECT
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
    last_changed_at
FROM {{ ref('cur_customers') }}

{% endsnapshot %}