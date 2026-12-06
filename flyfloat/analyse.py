import json
from decimal import Decimal

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import ROOT, decision as d
from .db import connect

ORIGIN = "Vietnam"
LATE = 0.10  # cost of arriving late, share of value


def break_even(con, a: dict) -> list[dict]:
    cells = con.execute(
        """SELECT product, month, sum(all_value_usd) / sum(all_kg) AS value_per_kg
           FROM clean_lanes WHERE origin = ? AND month > (SELECT max(month) FROM imports) - INTERVAL 12 MONTH
           GROUP BY ALL ORDER BY ALL""", [ORIGIN]).df()
    summary = con.execute("SELECT * FROM value_density WHERE origin = ?", [ORIGIN]).df().set_index("product")
    rng = np.random.default_rng(7)

    def p_star(value_per_kg: float) -> float:
        prem = d.flight_premium(value_per_kg, a["air_rate"], a["sea_rate"])
        return d.break_even_probability(prem, a["gross_margin"], a["days_saved"], a["carrying_rate"])

    out = []
    for product, g in cells.groupby("product"):
        # resample the 12 months for a 95% range
        draws = np.median(rng.choice(g.value_per_kg.to_numpy(), (4000, len(g))), axis=1)
        lo, hi = np.percentile([p_star(x) for x in draws], [2.5, 97.5])
        s = summary.loc[product]
        out.append(dict(
            product=product, value_per_unit=s.value_per_unit, kg_per_unit=s.kg_per_unit, value_per_kg=s.value_per_kg,
            extra_cost_per_unit=s.value_per_unit * d.flight_premium(s.value_per_kg, a["air_rate"], a["sea_rate"]),
            premium=d.flight_premium(s.value_per_kg, a["air_rate"], a["sea_rate"]),
            p_lost_sale=p_star(s.value_per_kg), p_low=lo, p_high=hi, air_share=s.air_share,
            co2_air=d.co2_per_unit(s.kg_per_unit, a["air_km"], a["air_co2"]),
            co2_sea=d.co2_per_unit(s.kg_per_unit, a["sea_km"], a["sea_co2"])))
    return sorted(out, key=lambda r: r["p_lost_sale"])


def moved_line(con, a: dict) -> dict:
    # break-even $/kg at the rate paid over the last 12 months vs the current rate
    paid = con.execute("""SELECT sum(air_charge_usd) / sum(air_kg) FROM clean_lanes
                      WHERE month > (SELECT max(month) FROM imports) - INTERVAL 12 MONTH""").fetchone()[0]
    old, new = (d.break_even_value_per_kg(LATE, r, a["sea_rate"]) for r in (paid, a["air_rate"]))
    df = con.execute(
        """SELECT product, sum(air_kg) / 1000 AS flown_t,
                  coalesce(sum(air_kg) FILTER (air_value_per_kg < $old), 0) / 1000 AS below_old_t,
                  coalesce(sum(air_kg) FILTER (air_value_per_kg < $new), 0) / 1000 AS below_new_t
           FROM clean_lanes WHERE month > (SELECT max(month) FROM imports) - INTERVAL 12 MONTH
           GROUP BY product ORDER BY product""", {"old": old, "new": new}).df()
    t = df[["flown_t", "below_old_t", "below_new_t"]].sum()
    return dict(rate_paid=paid, rate_now=a["air_rate"], line_then=old, line_now=new,
                flown_t=t.flown_t, below_then_t=t.below_old_t, below_now_t=t.below_new_t,
                extra_bill_below_now_usd=t.below_new_t * 1000 * (a["air_rate"] - a["sea_rate"]),
                by_product=df.to_dict("records"))


def sorting(con) -> dict:
    df = con.execute("""SELECT product, origin, sum(all_value_usd) / sum(all_kg) AS value_per_kg,
                           sum(air_kg) / sum(air_kg + sea_kg) AS air_share, sum(value_usd) AS value_usd
                    FROM clean_lanes GROUP BY ALL ORDER BY ALL""").df()
    return dict(lanes=len(df), spearman=df.value_per_kg.corr(df.air_share, method="spearman"))


def tariff_pause(con) -> dict:
    # Apr-Jul 2025 pause. Headsets and webcams were on the tariff list, mice were exempt.
    s = con.execute("SELECT month, product, unusual_pp FROM monthly_air_share WHERE unusual_pp IS NOT NULL").df()
    s = s.pivot(index="month", columns="product", values="unusual_pp").rolling(4).mean().dropna()
    gap = s[["Headsets", "Webcams"]].mean(axis=1) - s["Mice"]
    event = pd.Timestamp("2025-07-01")  # 4-month window ending July
    others = gap[(gap.index < "2025-04-01") | (gap.index > "2025-10-01")]  # skip overlapping windows
    return dict(headsets_pp=s.loc[event, "Headsets"], webcams_pp=s.loc[event, "Webcams"], mice_pp=s.loc[event, "Mice"],
                gap_pp=gap[event], other_windows=len(others), as_large=int((others >= gap[event]).sum()))


def cleaning_sensitivity(a: dict) -> list[dict]:
    out = []
    for cut in (0.5, 1.0, 1.5, 2.0):
        con = connect(phantom_cutoff=cut)
        m, t = moved_line(con, a), tariff_pause(con)
        out.append(dict(cutoff_usd_per_kg=cut, below_line_then=m["below_then_t"] / m["flown_t"], below_line_now=m["below_now_t"] / m["flown_t"],
                        pause_gap_pp=t["gap_pp"], other_windows_as_large=t["as_large"]))
    return out


def forecast(con) -> dict:
    h = 3  # months ahead
    g = con.execute("SELECT product || ' ' || origin AS lane, month, sum(air_kg) a, sum(sea_kg) s, sum(air_value_usd + sea_value_usd) v FROM clean_lanes GROUP BY ALL").df()
    g = g[g.a + g.s > 2000].set_index(["lane", "month"])
    idx = pd.MultiIndex.from_product([sorted(g.index.levels[0]), pd.date_range(g.index.levels[1].min(), g.index.levels[1].max(), freq="MS")], names=["lane", "month"])
    g = g.reindex(idx)
    g["share"], g["dens"], g["size"] = g.a / (g.a + g.s), np.log(g.v / (g.a + g.s)), np.log(g.a + g.s)
    by, x = g.groupby(level="lane"), pd.DataFrame(index=g.index)
    for c in ("share", "dens"):
        x[f"{c}_last"] = by[c].shift(h)
        x[f"{c}_3m"] = by[c].transform(lambda z: z.shift(h).rolling(3, min_periods=1).mean())
        x[f"{c}_12m"] = by[c].transform(lambda z: z.shift(h).rolling(12, min_periods=4).mean())
    x["share_last_year"], x["size"], x["calendar_month"] = by["share"].shift(12), by["size"].shift(h), x.index.get_level_values("month").month
    when = g.index.get_level_values("month")
    ok = g.share.notna() & x[["share_last", "share_12m", "share_last_year"]].notna().all(axis=1)
    # retrain each month, only on data available at the time
    parts = []
    for t in pd.date_range("2025-01-01", when.max(), freq="MS"):
        train, test = ok & (when <= t - pd.DateOffset(months=h)), ok & (when == t)
        m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=150, learning_rate=0.05, min_samples_leaf=20, random_state=0)
        m.fit(x[train], g.share[train])
        parts.append(x[test].assign(actual=g.share[test], model=m.predict(x[test])))
    r = pd.concat(parts)
    mae = lambda c: float((r[c] - r.actual).abs().mean() * 100)
    return dict(forecasts=len(r), lanes=int(r.index.get_level_values(0).nunique()), model_mae_pp=mae("model"), last_value_mae_pp=mae("share_last"),
                avg_3m_mae_pp=mae("share_3m"), avg_12m_mae_pp=mae("share_12m"), last_year_mae_pp=mae("share_last_year"))


def traps(con) -> dict:
    one = lambda q: con.execute(q).fetchone()
    kb = {str(y): dict(zip(("units_m", "tonnes", "value_per_kg"), one(
        f"SELECT sum(units) / 1e6, sum(tonnes), sum(value_per_kg * tonnes) / sum(tonnes) FROM china_keyboards WHERE year(month) = {y} AND month(month) <= 9"))) for y in range(2022, 2027)}
    flagged = dict(con.execute("SELECT year(month)::VARCHAR, sum(share_flagged * tonnes) / sum(tonnes) FROM china_keyboards GROUP BY 1 ORDER BY 1").fetchall())
    iw = one("SELECT count(*), sum(air_kg + sea_kg) / 1000 FROM lanes WHERE impossible_weight")
    ph = one("SELECT sum(air_kg) FILTER (phantom_air) / 1000, sum(air_kg) FILTER (phantom_air) / sum(air_kg) FROM lanes")
    ex = one("""SELECT sum(air_kg) / 1000, sum(air_charge_usd) / sum(air_kg), sum(air_value_usd) / sum(air_kg) FROM lanes
                WHERE product = 'Headsets' AND origin = 'Vietnam' AND district = '11' AND month BETWEEN '2025-04-01' AND '2025-07-01'""")
    return dict(china_keyboards_jan_sep=kb, china_keyboards_flagged_share=flagged, impossible_weight_rows=iw[0], impossible_weight_t=iw[1], phantom_air_t=ph[0], phantom_air_share=ph[1],
                philadelphia_headsets=dict(tonnes=ex[0], air_rate=ex[1], value_per_kg=ex[2]))


def dataset(con) -> dict:
    r = con.execute("SELECT count(*), min(month)::VARCHAR, max(month)::VARCHAR, count(DISTINCT month), count(DISTINCT cty_code), count(DISTINCT district), sum(records), sum(value_usd) / 1e9 FROM imports").fetchone()
    return dict(zip(("rows", "first", "last", "months", "countries", "districts", "customs_records", "value_bn"), r))


def clean(x):
    # numpy and Decimal values don't serialise to json
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 4)
    if isinstance(x, (np.integer, Decimal)):
        return int(x)
    return x


def main() -> None:
    a, con = d.assumptions(), connect()
    res = dict(dataset=dataset(con), break_even=break_even(con, a), moved_line=moved_line(con, a), sorting=sorting(con),
               tariff_pause=tariff_pause(con), cleaning_sensitivity=cleaning_sensitivity(a), forecast=forecast(con), traps=traps(con))
    text = json.dumps(clean(res), indent=2)
    (ROOT / "reports" / "results.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
