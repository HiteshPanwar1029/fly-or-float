-- last 12 months, median so one bad month doesn't skew it
CREATE OR REPLACE VIEW value_density AS
WITH monthly AS (
    SELECT
        month, product, origin,
        sum(units)                          AS units,
        sum(all_value_usd) / sum(all_kg)    AS value_per_kg,
        sum(all_kg) / sum(units)            AS kg_per_unit,
        sum(air_kg)                         AS air_kg,
        sum(sea_kg)                         AS sea_kg
    FROM clean_lanes
    WHERE month > (SELECT max(month) FROM imports) - INTERVAL 12 MONTH
    GROUP BY ALL
    HAVING sum(all_kg) > 0 AND sum(units) > 0
)
SELECT
    product, origin,
    sum(units)                           AS units,
    median(value_per_kg)                 AS value_per_kg,
    median(kg_per_unit)                  AS kg_per_unit,
    median(value_per_kg * kg_per_unit)   AS value_per_unit,
    sum(air_kg) / sum(air_kg + sea_kg)   AS air_share
FROM monthly
GROUP BY product, origin
HAVING sum(units) > 100000;
