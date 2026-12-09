-- Q1 : Quel revenu mensuel est à risque, par ville ? (clients dont l'usage baisse de plus de 30 % sur 2 semaines)
WITH customer_windows AS (
    SELECT
        customer_id,
        AVG(CASE WHEN date_key BETWEEN DATE_SUB(DATE('{{ var("run_date") }}'), INTERVAL 13 DAY) AND DATE_SUB(DATE('{{ var("run_date") }}'), INTERVAL 7 DAY) THEN data_mb END) AS avg_data_w1,
        AVG(CASE WHEN date_key BETWEEN DATE_SUB(DATE('{{ var("run_date") }}'), INTERVAL 6 DAY) AND DATE('{{ var("run_date") }}') THEN data_mb END) AS avg_data_w2
    FROM {{ ref('fct_daily_usage') }}
    GROUP BY customer_id
),
at_risk_customers AS (
    SELECT customer_id
    FROM customer_windows
    WHERE avg_data_w1 > 0
      AND ((avg_data_w2 - avg_data_w1) / avg_data_w1) < -0.30
)
SELECT
    c.city,
    COUNT(DISTINCT c.customer_id) AS at_risk_customers_count,
    ROUND(SUM(c.monthly_price_mad), 2) AS monthly_revenue_at_risk_mad
FROM {{ ref('dim_customer') }} c
JOIN at_risk_customers r ON c.customer_id = r.customer_id
WHERE c.is_current = TRUE
  AND c.status = 'active'
GROUP BY c.city
ORDER BY monthly_revenue_at_risk_mad DESC