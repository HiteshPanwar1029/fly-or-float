# Three traps in the data

The rules are in [`sql/02_lanes.sql`](../sql/02_lanes.sql). Nothing is deleted. Bad rows are flagged, and the analysis leaves them out.

## 1. Keyboards that are not keyboards

![Chinese keyboards](../reports/figures/keyboards.png)

| January to September | Units | Tonnes | Value per kg |
|---|---|---|---|
| 2024 | 47M | 64,000 | $14.34 |
| 2026 | 191M | 336,000 | $2.12 |

That is more than one new keyboard for every two Americans in nine months, at about $4 each. Keyboards are currently duty-free from China while most other goods are not. The pattern fits other goods being declared as keyboards, but this data cannot prove it.

**Rule:** Chinese keyboards are left out of the analysis. Rows under $5 a kilo are flagged. In 2022 that caught 1% of the weight. In 2026 it catches 97%.

**Why it matters to a real importer:** anyone using this code as a market benchmark is measuring something else, and a code under suspicion can mean more inspections for honest shipments.

## 2. Planes that were ships

In April to July 2025, Philadelphia recorded 11,469 tonnes of headsets arriving from Vietnam by air. The freight bill was $0.75 a kilo. That is a sea price, so these were almost certainly ships recorded as planes. Left in, they make headsets look like they more than doubled their air share.

**Rule:** if declared air freight is under $1 a kilo, how the goods travelled is treated as unknown. That covers 24% of "air" weight. Some of it is express parcels, where carriers under-report freight.

The cut-off is a judgement, so I tested others:

| Cut-off per kg | Flown weight below the line, before and now | Headsets and webcams vs mice, tariff pause |
|---|---|---|
| $0.50 | 11% to 21% | +18 points |
| **$1.00** | **10% to 18%** | **+9 points** |
| $1.50 | 8% to 16% | +8 points |
| $2.00 | 8% to 14% | +7 points |

The direction never changes. At $2.00, one of the 23 comparison windows is as large as the tariff pause.

## 3. Keyboards weighing 127 kg each

In March 2026, El Paso logged 65,036 keyboards from Vietnam weighing 8,258 tonnes. Someone slipped a decimal. That single row cut the value per kilo of all Vietnamese keyboards that month from about $30 to $3.

**Rule:** drop rows where a unit weighs more than 20 times what is typical for that product. This removes under 0.5% of trade by value. Headline figures also use the median month, so one bad month cannot move them.
