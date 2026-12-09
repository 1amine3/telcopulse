-- Q2 : Quelles offres ont le plus fort taux de résiliation ?
SELECT
    p.plan_code,
    p.plan_name,
    p.plan_type,
    COUNT(DISTINCT c.customer_id) AS total_customers,
    COUNT(DISTINCT CASE WHEN c.status = 'churned' THEN c.customer_id END) AS churned_customers,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN c.status = 'churned' THEN c.customer_id END)
        / NULLIF(COUNT(DISTINCT c.customer_id), 0),
        2
    ) AS churn_rate_pct
FROM {{ ref('dim_customer') }} c
JOIN {{ ref('dim_plan') }} p ON c.plan_code = p.plan_code
WHERE c.is_current = TRUE
GROUP BY p.plan_code, p.plan_name, p.plan_type
ORDER BY churn_rate_pct DESC