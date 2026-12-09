WITH cities AS (
    SELECT DISTINCT city
    FROM {{ ref('cur_customers') }}
    WHERE city IS NOT NULL
)
SELECT
    UPPER(SUBSTR(REGEXP_REPLACE(city, r'[^A-Za-z]', ''), 1, 3)) AS city_code,
    city AS city_name,
    CASE city
        WHEN 'Casablanca' THEN 'Casablanca-Settat'
        WHEN 'Mohammedia' THEN 'Casablanca-Settat'
        WHEN 'El Jadida' THEN 'Casablanca-Settat'
        WHEN 'Rabat' THEN 'Rabat-Salé-Kénitra'
        WHEN 'Salé' THEN 'Rabat-Salé-Kénitra'
        WHEN 'Kénitra' THEN 'Rabat-Salé-Kénitra'
        WHEN 'Marrakech' THEN 'Marrakech-Safi'
        WHEN 'Safi' THEN 'Marrakech-Safi'
        WHEN 'Tanger' THEN 'Tanger-Tétouan-Al Hoceïma'
        WHEN 'Tétouan' THEN 'Tanger-Tétouan-Al Hoceïma'
        WHEN 'Fès' THEN 'Fès-Meknès'
        WHEN 'Meknès' THEN 'Fès-Meknès'
        WHEN 'Agadir' THEN 'Souss-Massa'
        WHEN 'Oujda' THEN 'Oriental'
        WHEN 'Nador' THEN 'Oriental'
        WHEN 'Laâyoune' THEN 'Laâyoune-Sakia El Hamra'
        ELSE 'Autre Région'
    END AS region
FROM cities