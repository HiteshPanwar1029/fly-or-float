CREATE OR REPLACE VIEW lanes AS
WITH base AS (
    SELECT
        i.*, p.product, o.origin,
        air_charge_usd / nullif(air_kg, 0)                          AS air_rate,
        sea_charge_usd / nullif(sea_kg, 0)                          AS sea_rate,
        air_value_usd / nullif(air_kg, 0)                           AS air_value_per_kg,
        sea_value_usd / nullif(sea_kg, 0)                           AS sea_value_per_kg,
        (air_value_usd + sea_value_usd) / nullif(air_kg + sea_kg, 0) AS value_per_kg
    FROM imports i
    JOIN products p USING (hs10)
    JOIN origins o USING (cty_code)
),
typical AS (
    SELECT product, median((air_kg + sea_kg) / units) AS typical_kg
    FROM base
    WHERE units > 0 AND air_kg + sea_kg > 0
    GROUP BY product
)
SELECT
    base.*,
    -- under $1/kg is a sea price, so probably miscoded
    coalesce(air_rate < 1.0, false)                                              AS phantom_air,
    -- a boxed keyboard is about 1 kg, so under $5/kg looks wrong
    product = 'Keyboards' AND origin = 'China' AND coalesce(value_per_kg < 5, true) AS not_a_keyboard,
    -- weight typos, e.g. El Paso Mar 2026 has keyboards at 127 kg each
    coalesce((air_kg + sea_kg) / nullif(units, 0) > 20 * typical_kg, false)      AS impossible_weight
FROM base
JOIN typical USING (product);

-- China keyboards dropped completely, can't split the real ones from the rest
CREATE OR REPLACE VIEW clean_lanes AS
SELECT
    month, product, origin, district, units, value_usd,
    air_kg + sea_kg               AS all_kg,         -- includes phantom air
    air_value_usd + sea_value_usd AS all_value_usd,
    CASE WHEN phantom_air THEN 0 ELSE air_kg END         AS air_kg,
    CASE WHEN phantom_air THEN 0 ELSE air_value_usd END  AS air_value_usd,
    CASE WHEN phantom_air THEN 0 ELSE air_charge_usd END AS air_charge_usd,
    CASE WHEN phantom_air THEN NULL ELSE air_value_per_kg END AS air_value_per_kg,
    sea_kg, sea_value_usd, sea_charge_usd, sea_value_per_kg
FROM lanes
WHERE NOT impossible_weight
  AND NOT (product = 'Keyboards' AND origin = 'China');
