CREATE OR REPLACE VIEW china_keyboards AS
SELECT
    month,
    sum(units)                                                                AS units,
    sum(air_kg + sea_kg) / 1000                                               AS tonnes,
    sum(air_value_usd + sea_value_usd) / sum(air_kg + sea_kg)                 AS value_per_kg,
    sum(duty_usd) / sum(dutiable_base_usd)                                    AS duty_rate,
    coalesce(sum(air_kg + sea_kg) FILTER (not_a_keyboard), 0) / sum(air_kg + sea_kg) AS share_flagged
FROM lanes
WHERE product = 'Keyboards' AND origin = 'China'
GROUP BY month;
