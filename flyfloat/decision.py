# all costs here are a share of customs value, e.g. 0.09 = 9%
import csv

from . import ROOT


def assumptions() -> dict[str, float]:
    with open(ROOT / "ref" / "assumptions.csv", newline="") as f:
        return {r["name"]: float(r["value"]) for r in csv.DictReader(f)}


def flight_premium(value_per_kg: float, air_rate: float, sea_rate: float) -> float:
    return (air_rate - sea_rate) / value_per_kg


def lateness_cost(p_lost_sale: float, gross_margin: float, days_saved: float, carrying_rate: float, tariff_step: float = 0.0) -> float:
    # gm / (1 - gm) turns margin on sales into margin on cost
    return p_lost_sale * gross_margin / (1 - gross_margin) + carrying_rate * days_saved / 365 + tariff_step


def break_even_probability(premium: float, gross_margin: float, days_saved: float, carrying_rate: float, tariff_step: float = 0.0) -> float:
    # can go above 1, meaning air never pays
    other = lateness_cost(0, gross_margin, days_saved, carrying_rate, tariff_step)
    return max(0.0, (premium - other) * (1 - gross_margin) / gross_margin)


def break_even_value_per_kg(cost_of_late: float, air_rate: float, sea_rate: float) -> float:
    return (air_rate - sea_rate) / cost_of_late


def co2_per_unit(kg: float, km: float, factor: float) -> float:
    return kg / 1000 * km * factor  # factor is per tonne-km
