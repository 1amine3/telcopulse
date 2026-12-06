SELECT
    TRIM(ticket_id) AS ticket_id,
    TRIM(customer_id) AS customer_id,
    TIMESTAMP(created_at) AS created_at,
    DATE(created_at) AS ticket_date,
    LOWER(TRIM(channel)) AS channel,
    LOWER(TRIM(language)) AS language,
    LOWER(TRIM(category)) AS category,
    TRIM(text) AS complaint_text,
    event_date,
    _ingested_at,
    _source_file
FROM {{ source('raw', 'tickets') }}
WHERE TIMESTAMP(created_at) <= CURRENT_TIMESTAMP()
  AND LOWER(TRIM(language)) IN ('fr', 'darija', 'ar')