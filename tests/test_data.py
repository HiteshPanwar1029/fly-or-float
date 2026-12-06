import duckdb
import pytest

from flyfloat import ROOT
from flyfloat.db import connect
from flyfloat.ingest import months, reconcile


@pytest.fixture(scope="module")
def con():
    return connect()


def one(con, q):
    return con.execute(q).fetchone()


def test_parse_month(tmp_path):
    def line(records, value, air_kg):
        nums = [0] * 44
        nums[0], nums[10], nums[14] = records, value, air_kg  # cards_mo, gen_val_mo, air_wgt_mo
        return "8471602000" + "5520" + "  " + "27" + "27" + "00" + "2026" + "03" + "".join(f"{n:15d}" for n in nums)

    f = tmp_path / "d.txt"
    f.write_text("\n".join([line(2, 500, 40), line(1, 100, 5), line(0, 0, 0)]) + "\n")
    sql = (ROOT / "sql" / "01_parse_month.sql").read_text().format(path=f.as_posix())
    rows = duckdb.connect().execute(f"SELECT month::VARCHAR, cty_code, district, records, value_usd, air_kg FROM ({sql})").fetchall()
    assert rows == [("2026-03-01", "5520", "27", 3, 600, 45)]


def test_reconcile_fails_on_mismatch(tmp_path):
    p = tmp_path / "2601.parquet"
    with duckdb.connect() as c:
        c.execute(f"COPY (SELECT 'x' AS hs10, 1 AS units, 2 AS value_usd, 3 AS air_kg, 4 AS air_charge_usd) TO '{p.as_posix()}' (FORMAT parquet)")
        good = {"units": 1, "value_usd": 2, "air_kg": 3, "air_charge_usd": 4}
        reconcile(c, p, {"x": good})
        with pytest.raises(ValueError):
            reconcile(c, p, {"x": good | {"value_usd": 3}})


def test_months():
    assert months("2025-11", "2026-02") == ["2511", "2512", "2601", "2602"]


def test_no_missing_months_or_products(con):
    n, first, last, products = one(con, "SELECT count(DISTINCT month), min(month), max(month), count(DISTINCT hs10) FROM imports")
    assert n == (last.year - first.year) * 12 + last.month - first.month + 1
    assert products == 7


def test_no_duplicate_rows(con):
    assert one(con, "SELECT count(*) - count(DISTINCT (month, hs10, cty_code, district)) FROM imports")[0] == 0


def test_known_bad_records_are_flagged(con):
    assert one(con, "SELECT bool_and(phantom_air) FROM lanes WHERE product = 'Headsets' AND origin = 'Vietnam' AND district = '11' AND month = '2025-05-01'")[0]
    assert one(con, "SELECT bool_and(impossible_weight) FROM lanes WHERE product = 'Keyboards' AND origin = 'Vietnam' AND district = '24' AND month = '2026-03-01'")[0]


def test_weight_rule_drops_under_half_a_percent(con):
    assert one(con, "SELECT sum(value_usd) FILTER (impossible_weight) / sum(value_usd) FROM lanes")[0] < 0.005
