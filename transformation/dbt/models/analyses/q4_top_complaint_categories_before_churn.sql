-- Q4 : Quels motifs de plainte précèdent le plus souvent une résiliation ?
WITH churned_customers AS (
    SELECT
        customer_id,
        DATE(valid_from) AS churn_date
    FROM {{ ref('dim_customer') }}
    WHERE status = 'churned'
)
SELECT
    t.category AS complaint_category,
    COUNT(DISTINCT t.ticket_id) AS tickets_before_churn,
    COUNT(DISTINCT t.customer_id) AS impacted_churned_customers
FROM {{ ref('cur_tickets') }} t
JOIN churned_customers c
    ON t.customer_id = c.customer_id
    AND t.ticket_date BETWEEN DATE_SUB(c.churn_date, INTERVAL 14 DAY) AND c.churn_date
GROUP BY t.category
ORDER BY tickets_before_churn DESC