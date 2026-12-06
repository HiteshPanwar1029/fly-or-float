# Fly or Float

**When is air freight worth paying for on a mouse, a keyboard or a webcam?**

Flying a mouse from Vietnam to the US costs about $1.37 more than shipping it by sea. That pays off once there is roughly a **9% chance of losing the sale** while it is on the water. A keyboard needs **30%**.

![Break-even risk by product](reports/figures/break_even.png)

This answers that question for seven kinds of PC peripherals, using 57 months of US customs data.

## Why it matters now

Logitech told investors in October 2026 that rush air freight would take [0.3 to 0.4 points off its gross margin](https://s25.q4cdn.com/933964201/files/content_files/Logitech-Q2-FY27-Earnings-Transcript-md.pdf) in the December quarter. Every company shipping these goods is making the same choice, usually one urgent order at a time. [Why I picked this problem](docs/why_this_problem.md).

## What I found

**1. Value per kilo decides it.** If arriving late costs 10% of a product's value, fly anything worth more than about $68 a kilo and ship the rest. Mice from Vietnam are worth $83 a kilo. Keyboards are worth $27.

**2. Dearer air freight moved the line.** Over the last 12 months importers paid about $4.43 a kilo, which put the line at $41. At November's $7.08 it is $68. The share of flown weight that no longer pays went from 10% to 18%.

**3. Importers mostly behave this way already.** Across 34 product and country pairs, the more a kilo is worth, the more of it flies (rank correlation 0.80).

**4. Tariffs change the maths.** When the US paused its new tariffs from April to July 2025, headsets, which were exposed, flew 8 points more than usual. Mice, which were [exempt](https://www.cta.tech/media/sjmly1vf/cta_reciprocaltariffspaper56.pdf), did not. Webcams moved earlier and peaked in March. I compared the gap with 23 other four-month windows and none was as large. Those windows overlap, so read this as strong evidence, not proof.

![Air share during the tariff pause](reports/figures/tariff_pause.png)

**5. Forecasting did not add much.** A gradient boosting model predicts the share flown three months ahead with an average error of 7.7 points. A plain 12-month average gets 8.0. I would use the average.

## The data lies in three places

Customs data looks official and still contains nonsense. Each of these would have given me a wrong answer. [Details and rules](docs/data_traps.md).

- **Keyboards that are not keyboards.** Chinese "keyboard" tonnage is up fivefold since 2024, at $2 a kilo.
- **Planes that were ships.** A quarter of "air" weight from Asia was charged under $1 a kilo, which no airline offers.
- **Keyboards weighing 127 kg each.** A typo in El Paso.

## Run it

```bash
docker build -t fly-or-float . && docker run -p 8501:8501 fly-or-float
```

Then open http://localhost:8501 and test your own product, freight rate and risk.

Without Docker:

```bash
pip install -r requirements.txt
streamlit run app/app.py          # the app
python -m flyfloat.analyse        # every number above, written to reports/results.json
python -m flyfloat.charts         # the charts
python -m pytest                  # the tests
python -m flyfloat.ingest         # rebuild the data from census.gov (about 9 GB of downloads)
```

| Folder | What is in it |
|---|---|
| `sql/` | Parsing, cleaning and the main tables, in DuckDB SQL |
| `flyfloat/` | Download, decision maths, analysis and charts, in Python |
| `app/` | The Streamlit app |
| `tableau/` | The Tableau dashboard and the script that builds it |
| `ref/assumptions.csv` | Every assumption, with its source |

## Data

[US Census Bureau, U.S. Imports of Merchandise](https://www.census.gov/foreign-trade/data/IMDB.html), January 2022 to September 2026. The committed file has 73,313 rows: one product, from one country, through one customs district, in one month. Every month is checked against the product totals Census publishes, and the build stops if any differ.

Emissions use the [UK government's 2026 conversion factors](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2026). Flying that mouse adds about 2.3 kg of CO₂e. Logitech puts the whole life of its [M100 mouse at 1.73 kg](https://www.logitech.com/content/dam/logitech/en/sustainability/pdf/reporting/product-carbon-footprint-studies-for-logitech-products.pdf).

## Limits

- It covers all US importers, not one company. A real decision needs your own costs, margins and demand.
- Tariff codes are broad. "Mice" includes other input devices, "webcams" includes security cameras, and "headsets" includes earbuds.
- Customs value stands in for product cost. The margin (45%), days saved (25) and holding cost (10% a year) are assumptions you can change in the app.
- Averages hide the range. A premium mouse can be worth flying when a basic one is not.
- The air rate is a published market figure, not customs data. Declared freight charges lag the spot market.

## Credits

Built by Hitesh Panwar. The idea that choosing air or sea reveals the value of time comes from [Hummels and Schaur (2013)](https://www.nber.org/papers/w17758). The [Coalition for a Prosperous America](https://prosperousamerica.org/dont-be-misled-by-the-falling-value-of-chinese-imports/) flagged the keyboard anomaly first. Not affiliated with Logitech. Code is under the MIT licence.
