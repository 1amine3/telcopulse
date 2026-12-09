{{
    config(
        materialized='incremental',
        incremental_strategy='insert_overwrite',
        partition_by={
            "field": "date_key",
            "data_type": "date",
            "granularity": "day"
        },
        cluster_by=["customer_sk"],
        unique_key=['customer_id', 'date_key']
    )
}}

WITH usage_dedup AS (
    SELECT * EXCEPT(rn)
    FROM (
        SELECT
            *,
            ROW_NUMBER() OVER (PARTITION BY cdr_id ORDER BY _ingested_at DESC) AS rn
        FROM {{ ref('cur_usage') }}
        {% if is_incremental() %}
        WHERE usage_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 3 DAY)
        {% endif %}
    )
    WHERE rn = 1
),

daily_usage_agg AS (
    SELECT
        customer_id,
        usage_date AS date_key,
        ANY_VALUE(city) AS city,
        SUM(voice_minutes) AS voice_minutes,
        SUM(sms_count) AS sms_count,
        SUM(data_mb) AS data_mb,
        SUM(recharge_mad) AS recharge_mad
    FROM usage_dedup
    GROUP BY customer_id, usage_date
),

daily_tickets_agg AS (
    SELECT
        customer_id,
        ticket_date AS date_key,
        COUNT(DISTINCT ticket_id) AS nb_tickets
    FROM {{ ref('cur_tickets') }}
    {% if is_incremental() %}
    WHERE ticket_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 3 DAY)
    {% endif %}
    GROUP BY customer_id, ticket_date
)

SELECT
    c.customer_sk,
    u.customer_id,
    c.plan_code,
    ci.city_code,
    u.date_key,
    u.voice_minutes,
    u.sms_count,
    u.data_mb,
    u.recharge_mad,
    COALESCE(t.nb_tickets, 0) AS nb_tickets
FROM daily_usage_agg u
LEFT JOIN {{ ref('dim_customer') }} c
    ON u.customer_id = c.customer_id
    AND TIMESTAMP(u.date_key) >= c.valid_from
    AND TIMESTAMP(u.date_key) < c.valid_to
LEFT JOIN {{ ref('dim_city') }} ci
    ON COALESCE(c.city, u.city) = ci.city_name
LEFT JOIN daily_tickets_agg t
    ON u.customer_id = t.customer_id
    AND u.date_key = t.date_key