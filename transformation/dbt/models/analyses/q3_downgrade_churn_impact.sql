-- Q3 : Les clients qui passent à une offre moins chère résilient-ils plus souvent ? (réponse possible seulement grâce au SCD2)
WITH version_history AS (
    SELECT
        customer_id,
        plan_code,
        monthly_price_mad,
        status,
        is_current,
        LAG(monthly_price_mad) OVER (PARTITION BY customer_id ORDER BY valid_from) AS prev_price_mad
    FROM {{ ref('dim_customer') }}
),
downgrade_flags AS (
    SELECT
        customer_id,
        MAX(CASE WHEN prev_price_mad IS NOT NULL AND monthly_price_mad < prev_price_mad THEN 1 ELSE 0 END) AS has_downgraded
    FROM version_history
    GROUP BY customer_id
)
SELECT
    CASE WHEN d.has_downgraded = 1 THEN 'Downgrade (offre moins chère)' ELSE 'Sans downgrade' END AS customer_segment,
    COUNT(DISTINCT c.customer_id) AS total_customers,
    COUNT(DISTINCT CASE WHEN c.status = 'churned' THEN c.customer_id END) AS churned_customers,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN c.status = 'churned' THEN c.customer_id END)
        / NULLIF(COUNT(DISTINCT c.customer_id), 0),
        2
    ) AS churn_rate_pct
FROM {{ ref('dim_customer') }} c
JOIN downgrade_flags d ON c.customer_id = d.customer_id
WHERE c.is_current = TRUE
GROUP BY customer_segment
ORDER BY churn_rate_pct DESC