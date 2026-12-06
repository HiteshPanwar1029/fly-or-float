import duckdb

from . import ROOT


def connect(phantom_cutoff: float = 1.0) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    src = (ROOT / "data" / "peripherals_imports.parquet").as_posix()
    con.execute(f"CREATE TABLE imports AS SELECT * FROM '{src}'")
    for name in ("products", "origins"):
        path = (ROOT / "ref" / f"{name}.csv").as_posix()
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv('{path}', all_varchar = true)")
    for f in sorted((ROOT / "sql").glob("0[2-9]_*.sql")):
        con.execute(f.read_text().replace("air_rate < 1.0", f"air_rate < {phantom_cutoff}"))
    return con
