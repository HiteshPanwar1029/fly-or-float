import pytest

from flyfloat import decision as d


def test_break_even_by_hand():
    # (8 - 0.40) / 80
    premium = d.flight_premium(80, air_rate=8, sea_rate=0.4)
    assert premium == pytest.approx(0.095)
    # 36.5 days at 10% a year is 1%, and at 50% margin a lost sale costs 100% of cost
    assert d.break_even_probability(premium, 0.5, 36.5, 0.10) == pytest.approx(0.085)


def test_costs_equal_at_break_even():
    premium = d.flight_premium(60, 7, 0.3)
    p = d.break_even_probability(premium, 0.45, 25, 0.10)
    assert d.lateness_cost(p, 0.45, 25, 0.10) == pytest.approx(premium)


def test_tariff_above_premium():
    assert d.break_even_probability(0.08, 0.45, 25, 0.10, tariff_step=0.10) == 0


def test_higher_air_rate_raises_threshold():
    assert d.break_even_value_per_kg(0.10, 7, 0.3) > d.break_even_value_per_kg(0.10, 4, 0.3)
