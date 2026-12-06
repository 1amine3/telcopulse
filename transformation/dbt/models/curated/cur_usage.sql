SELECT
    TRIM(cdr_id) AS cdr_id,
    TRIM(customer_id) AS customer_id,
    DATE(usage_date) AS usage_date,
    INITCAP(TRIM(city)) AS city,
    CAST(voice_minutes AS FLOAT64) AS voice_minutes,
    CAST(sms_count AS INT64) AS sms_count,
    CAST(data_mb AS FLOAT64) AS data_mb,
    CAST(recharge_mad AS FLOAT64) AS recharge_mad,
    event_date,
    _ingested_at,
    _source_file
FROM {{ source('raw', 'usage') }}
WHERE voice_minutes >= 0
  AND voice_minutes <= 1440
  AND sms_count >= 0
  AND data_mb >= 0
  AND recharge_mad >= 0
  AND DATE(usage_date) <= CURRENT_DATE()