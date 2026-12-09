WITH date_spine AS (
    SELECT day AS date_key
    FROM UNNEST(GENERATE_DATE_ARRAY('2026-01-01', '2027-12-31', INTERVAL 1 DAY)) AS day
)
SELECT
    date_key,
    EXTRACT(YEAR FROM date_key) AS year,
    EXTRACT(MONTH FROM date_key) AS month,
    FORMAT_DATE('%B', date_key) AS month_name,
    EXTRACT(ISOWEEK FROM date_key) AS week_of_year,
    EXTRACT(DAY FROM date_key) AS day_of_month,
    EXTRACT(DAYOFWEEK FROM date_key) AS day_of_week, -- 1=Dimanche, 7=Samedi
    EXTRACT(DAYOFWEEK FROM date_key) IN (1, 7) AS is_weekend,
    CASE
        WHEN FORMAT_DATE('%m-%d', date_key) IN ('01-01', '01-11', '01-14', '05-01', '07-30', '08-14', '08-20', '08-21', '11-06', '11-18') THEN TRUE
        ELSE FALSE
    END AS is_moroccan_holiday,
    CASE FORMAT_DATE('%m-%d', date_key)
        WHEN '01-01' THEN 'Nouvel An'
        WHEN '01-11' THEN 'Manifeste de l\'Indépendance'
        WHEN '01-14' THEN 'Nouvel An Amazigh'
        WHEN '05-01' THEN 'Fête du Travail'
        WHEN '07-30' THEN 'Fête du Trône'
        WHEN '08-14' THEN 'Oued Eddahab'
        WHEN '08-20' THEN 'Révolution du Roi et du Peuple'
        WHEN '08-21' THEN 'Fête de la Jeunesse'
        WHEN '11-06' THEN 'Marche Verte'
        WHEN '11-18' THEN 'Fête de l\'Indépendance'
        ELSE NULL
    END AS holiday_name
FROM date_spine