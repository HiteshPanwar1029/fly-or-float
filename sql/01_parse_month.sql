-- IMP_DETL.TXT is fixed width, layout here:
-- https://www.census.gov/foreign-trade/reference/products/layouts/imdb.html
WITH lines AS (
    SELECT line
    FROM read_csv('{path}', columns = {{'line': 'VARCHAR'}}, delim = '\x01', header = false, quote = '', escape = '')
),
typed AS (
    SELECT
        substr(line, 1, 10)                                                   AS hs10,
        substr(line, 11, 4)                                                   AS cty_code,
        substr(line, 17, 2)                                                   AS district,
        make_date(substr(line, 23, 4)::INT, substr(line, 27, 2)::INT, 1)      AS month,
        trim(substr(line, 29, 15))::BIGINT                                    AS records,
        trim(substr(line, 74, 15))::BIGINT                                    AS dutiable_base_usd,  -- imports for consumption
        trim(substr(line, 104, 15))::BIGINT                                   AS duty_usd,
        trim(substr(line, 149, 15))::BIGINT                                   AS units,
        trim(substr(line, 179, 15))::BIGINT                                   AS value_usd,          -- general imports
        trim(substr(line, 224, 15))::BIGINT                                   AS air_value_usd,
        trim(substr(line, 239, 15))::BIGINT                                   AS air_kg,
        trim(substr(line, 254, 15))::BIGINT                                   AS air_charge_usd,
        trim(substr(line, 269, 15))::BIGINT                                   AS sea_value_usd,
        trim(substr(line, 284, 15))::BIGINT                                   AS sea_kg,
        trim(substr(line, 299, 15))::BIGINT                                   AS sea_charge_usd
    FROM lines
)
SELECT
    month, hs10, cty_code, district,
    sum(records)::BIGINT           AS records,
    sum(units)::BIGINT             AS units,
    sum(value_usd)::BIGINT         AS value_usd,
    sum(dutiable_base_usd)::BIGINT AS dutiable_base_usd,
    sum(duty_usd)::BIGINT          AS duty_usd,
    sum(air_value_usd)::BIGINT     AS air_value_usd,
    sum(air_kg)::BIGINT            AS air_kg,
    sum(air_charge_usd)::BIGINT    AS air_charge_usd,
    sum(sea_value_usd)::BIGINT     AS sea_value_usd,
    sum(sea_kg)::BIGINT            AS sea_kg,
    sum(sea_charge_usd)::BIGINT    AS sea_charge_usd
FROM typed
-- rows with no activity this month only hold year-to-date totals
WHERE records > 0 OR value_usd > 0 OR dutiable_base_usd > 0
GROUP BY ALL
ORDER BY ALL
