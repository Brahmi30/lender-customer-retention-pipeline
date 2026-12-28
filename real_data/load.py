"""Load the Berka transaction, account and loan files into DuckDB."""
from pathlib import Path
import duckdb

ROOT = Path(__file__).parent
con = duckdb.connect(str(ROOT / "berka.duckdb"))
con.execute("create schema if not exists raw")
for name in ["account", "trans", "loan"]:
    path = (ROOT / "data" / f"{name}.csv").as_posix()
    con.execute(f"create or replace table raw.{name} as select * from "
                f"read_csv('{path}', delim=';', header=true, all_varchar=true)")
    print(name, con.execute(f"select count(*) from raw.{name}").fetchone()[0])
con.close()
