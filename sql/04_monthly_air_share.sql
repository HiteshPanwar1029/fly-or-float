-- usual_share = same month, average of previous two years (air freight is seasonal)
CREATE OR REPLACE VIEW monthly_air_share AS
WITH m AS (
    SELECT month, product,
           sum(air_kg) AS air_kg, sum(sea_kg) AS sea_kg,
           sum(air_kg) / sum(air_kg + sea_kg) AS air_share
    FROM clean_lanes
    GROUP BY month, product
)
SELECT
    *,
    (lag(air_share, 12) OVER w + lag(air_share, 24) OVER w) / 2             AS usual_share,
    air_share - (lag(air_share, 12) OVER w + lag(air_share, 24) OVER w) / 2 AS unusual_pp
FROM m
WINDOW w AS (PARTITION BY product ORDER BY month);
