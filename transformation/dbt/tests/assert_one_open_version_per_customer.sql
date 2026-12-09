-- Vérifie qu'aucun client n'a plus d'une version ouverte simultanément dans dim_customer
SELECT
    customer_id,
    COUNT(*) AS open_versions_count
FROM {{ ref('dim_customer') }}
WHERE is_current = TRUE
GROUP BY customer_id
HAVING COUNT(*) > 1